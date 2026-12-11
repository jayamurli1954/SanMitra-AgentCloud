from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.db.context import set_transaction_tenant_context
from app.db.models import AgentCatalogue, AgentEntitlement, AuditEvent, Workspace, WorkspaceMembership

MIGRATOR_URL = os.getenv("POSTGRES_TEST_MIGRATOR_URL")
APP_URL = os.getenv("POSTGRES_TEST_APP_URL")

pytestmark = pytest.mark.skipif(
    not MIGRATOR_URL or not APP_URL,
    reason="POSTGRES_TEST_MIGRATOR_URL and POSTGRES_TEST_APP_URL are not configured",
)


@pytest.fixture(scope="module")
def pg_engines():
    migrator = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    # Force connection reuse (pool_size=1) to prove SET LOCAL never leaks across pooled requests.
    app_engine = create_engine(APP_URL, pool_size=1, max_overflow=0, pool_pre_ping=True)
    try:
        yield migrator, app_engine
    finally:
        app_engine.dispose()
        migrator.dispose()


def _create_verified_user(app_engine, *, email: str, subject: str) -> uuid.UUID:
    with Session(app_engine) as session:
        user_id = session.execute(
            text(
                "SELECT public.upsert_identity_user(:provider, :subject, :email, :name, true)"
            ),
            {
                "provider": "supabase",
                "subject": subject,
                "email": email,
                "name": "Test User",
            },
        ).scalar_one()
        session.commit()
        return user_id


def _create_workspace(
    app_engine,
    *,
    user_id: uuid.UUID,
    name: str,
    slug: str,
    country_code: str = "IN",
    base_currency: str = "INR",
    timezone: str = "Asia/Kolkata",
    locale: str = "en-IN",
    fy_start_month: int = 4,
) -> uuid.UUID:
    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=user_id)
        workspace_id = session.execute(
            text(
                """
                SELECT public.create_workspace_with_owner(
                    :name, :slug, :country_code, :base_currency, :timezone, :locale, :fy_start_month
                )
                """
            ),
            {
                "name": name,
                "slug": slug,
                "country_code": country_code,
                "base_currency": base_currency,
                "timezone": timezone,
                "locale": locale,
                "fy_start_month": fy_start_month,
            },
        ).scalar_one()
        session.commit()
        return workspace_id


def test_alembic_downgrade_and_reupgrade_roundtrip() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["DATABASE_URL"] = MIGRATOR_URL
    env["AGENTCLOUD_ENV"] = "test"

    for args in (["downgrade", "base"], ["upgrade", "head"]):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=backend_dir,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr


def test_cfo_agent_catalogue_is_seeded(pg_engines) -> None:
    _, app_engine = pg_engines
    with Session(app_engine) as session:
        agent = (
            session.query(AgentCatalogue)
            .filter(AgentCatalogue.agent_key == "cfo_agent")
            .one_or_none()
        )
        assert agent is not None
        assert agent.status == "active"


def test_runtime_role_privileges_and_security_definer_hardening(pg_engines) -> None:
    _, app_engine = pg_engines
    with app_engine.connect() as conn:
        role_flags = conn.execute(
            text(
                """
                SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb
                FROM pg_roles WHERE rolname = 'agentcloud_app'
                """
            )
        ).one()
        assert role_flags == (False, False, False, False)

        # IS-01: PUBLIC must not have EXECUTE on SECURITY DEFINER bootstrap functions.
        public_exec_ws = conn.execute(
            text(
                """
                SELECT has_function_privilege(
                    'public',
                    'public.create_workspace_with_owner(text, text, char(2), char(3), text, text, smallint)',
                    'EXECUTE'
                )
                """
            )
        ).scalar_one()
        assert public_exec_ws is False

        # IS-02: Runtime role must not own protected tables or perform DDL/TRUNCATE/escalation.
        owned_count = conn.execute(
            text("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tableowner = 'agentcloud_app'")
        ).scalar_one()
        assert owned_count == 0

        for forbidden_sql in (
            "CREATE TABLE public.rogue_table (id int)",
            "ALTER TABLE public.workspaces ADD COLUMN rogue text",
            "TRUNCATE TABLE public.audit_events",
            "SET ROLE agentcloud_migrator",
        ):
            with pytest.raises(ProgrammingError):
                conn.execute(text(forbidden_sql))
            conn.rollback()


def test_missing_tenant_context_is_default_deny(pg_engines) -> None:
    _, app_engine = pg_engines
    uid = _create_verified_user(
        app_engine, email=f"deny-{uuid.uuid4()}@example.com", subject=f"sub-{uuid.uuid4()}"
    )
    _create_workspace(app_engine, user_id=uid, name="Hidden Co", slug=f"hidden-{uuid.uuid4().hex[:8]}")

    with Session(app_engine) as session:
        # No set_transaction_tenant_context called -> default-deny 0 rows.
        assert session.query(Workspace).count() == 0
        assert session.query(AgentEntitlement).count() == 0
        assert session.query(AuditEvent).count() == 0


def test_cross_tenant_isolation_and_international_defaults(pg_engines) -> None:
    _, app_engine = pg_engines
    uid_a = _create_verified_user(
        app_engine, email=f"a-{uuid.uuid4()}@example.com", subject=f"sub-a-{uuid.uuid4()}"
    )
    uid_b = _create_verified_user(
        app_engine, email=f"b-{uuid.uuid4()}@example.com", subject=f"sub-b-{uuid.uuid4()}"
    )

    ws_a = _create_workspace(
        app_engine, user_id=uid_a, name="India Co", slug=f"in-{uuid.uuid4().hex[:8]}"
    )
    ws_b = _create_workspace(
        app_engine,
        user_id=uid_b,
        name="US Co",
        slug=f"us-{uuid.uuid4().hex[:8]}",
        country_code="US",
        base_currency="USD",
        timezone="America/New_York",
        locale="en-US",
        fy_start_month=1,
    )

    # Verify User A sees only Workspace A (INR defaults) and cannot see Workspace B.
    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid_a, workspace_id=ws_a)
        rows = session.query(Workspace).all()
        assert [r.id for r in rows] == [ws_a]
        assert rows[0].base_currency == "INR"
        assert rows[0].country_code == "IN"
        assert session.query(Workspace).filter(Workspace.id == ws_b).one_or_none() is None

        # User A cannot update Workspace B.
        updated = (
            session.query(Workspace)
            .filter(Workspace.id == ws_b)
            .update({"name": "Hijacked"})
        )
        assert updated == 0
        session.commit()

    # Verify Workspace B retained its non-INR international config.
    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid_b, workspace_id=ws_b)
        row_b = session.query(Workspace).one()
        assert row_b.name == "US Co"
        assert row_b.base_currency == "USD"
        assert row_b.timezone == "America/New_York"


def test_connection_pool_reuse_does_not_leak_tenant_context(pg_engines) -> None:
    _, app_engine = pg_engines
    uid = _create_verified_user(
        app_engine, email=f"pool-{uuid.uuid4()}@example.com", subject=f"sub-p-{uuid.uuid4()}"
    )
    ws_id = _create_workspace(
        app_engine, user_id=uid, name="Pool Co", slug=f"pool-{uuid.uuid4().hex[:8]}"
    )

    # Transaction 1 sets workspace context on the single pooled connection.
    with Session(app_engine) as session1:
        set_transaction_tenant_context(session1, user_id=uid, workspace_id=ws_id)
        assert session1.query(Workspace).count() == 1
        session1.commit()

    # Transaction 2 reuses the same physical connection without setting context.
    with Session(app_engine) as session2:
        assert session2.query(Workspace).count() == 0


def test_audit_events_modification_and_deletion_denied(pg_engines) -> None:
    _, app_engine = pg_engines
    uid = _create_verified_user(
        app_engine, email=f"audit-{uuid.uuid4()}@example.com", subject=f"sub-au-{uuid.uuid4()}"
    )
    ws_id = _create_workspace(
        app_engine, user_id=uid, name="Audit Co", slug=f"audit-{uuid.uuid4().hex[:8]}"
    )

    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid, workspace_id=ws_id)
        events = session.query(AuditEvent).all()
        assert len(events) >= 1

        with pytest.raises(ProgrammingError):
            session.execute(text("UPDATE public.audit_events SET outcome = 'denied'"))
        session.rollback()

        with pytest.raises(ProgrammingError):
            session.execute(text("DELETE FROM public.audit_events"))
        session.rollback()


def test_entitlement_self_grant_denied_for_runtime_role(pg_engines) -> None:
    _, app_engine = pg_engines
    uid = _create_verified_user(
        app_engine, email=f"ent-{uuid.uuid4()}@example.com", subject=f"sub-e-{uuid.uuid4()}"
    )
    ws_id = _create_workspace(
        app_engine, user_id=uid, name="Ent Co", slug=f"ent-{uuid.uuid4().hex[:8]}"
    )

    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid, workspace_id=ws_id)
        cfo_id = (
            session.query(AgentCatalogue.id)
            .filter(AgentCatalogue.agent_key == "cfo_agent")
            .scalar()
        )
        with pytest.raises(ProgrammingError):
            session.execute(
                text(
                    """
                    INSERT INTO public.agent_entitlements
                    (workspace_id, agent_id, status, grant_source, granted_by_actor)
                    VALUES (:wid, :aid, 'active', 'pilot_manual', 'self')
                    """
                ),
                {"wid": str(ws_id), "aid": str(cfo_id)},
            )
        session.rollback()


def test_concurrent_workspace_creation_is_atomic(pg_engines) -> None:
    _, app_engine = pg_engines
    uid1 = _create_verified_user(
        app_engine, email=f"c1-{uuid.uuid4()}@example.com", subject=f"sub-c1-{uuid.uuid4()}"
    )
    uid2 = _create_verified_user(
        app_engine, email=f"c2-{uuid.uuid4()}@example.com", subject=f"sub-c2-{uuid.uuid4()}"
    )
    shared_slug = f"dup-{uuid.uuid4().hex[:8]}"

    def run_create(uid: uuid.UUID, slug: str) -> uuid.UUID:
        return _create_workspace(app_engine, user_id=uid, name="Concurrent Co", slug=slug)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_create, uid1, shared_slug)
        f2 = pool.submit(run_create, uid2, shared_slug)
        results = []
        errors = []
        for f in (f1, f2):
            try:
                results.append(f.result())
            except IntegrityError as exc:
                errors.append(exc)

    assert len(results) == 1
    assert len(errors) == 1


def test_bootstrap_rejects_unauthenticated_context(pg_engines) -> None:
    _, app_engine = pg_engines
    with Session(app_engine) as session:
        with pytest.raises(Exception):
            session.execute(
                text("SELECT public.create_workspace_with_owner('NoAuth', 'noauth-co')")
            )
        session.rollback()
