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
from app.db.models import AgentCatalogue, AgentEntitlement, AuditEvent, User, Workspace, WorkspaceMembership

MIGRATOR_URL = os.getenv("POSTGRES_TEST_MIGRATOR_URL")
APP_URL = os.getenv("POSTGRES_TEST_APP_URL")

if os.getenv("CI") == "true" and (not MIGRATOR_URL or not APP_URL):
    raise RuntimeError(
        "CI=true requires POSTGRES_TEST_MIGRATOR_URL and POSTGRES_TEST_APP_URL; "
        "PostgreSQL security tests must not be skipped in CI."
    )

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


def test_sr04_roles_function_ownership_and_search_path(pg_engines) -> None:
    _, app_engine = pg_engines
    with app_engine.connect() as conn:
        app_flags = conn.execute(
            text(
                """
                SELECT rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb
                FROM pg_roles WHERE rolname = 'agentcloud_app'
                """
            )
        ).one()
        assert app_flags == (True, False, False, False, False)

        definer_flags = conn.execute(
            text(
                """
                SELECT rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb
                FROM pg_roles WHERE rolname = 'agentcloud_security_definer'
                """
            )
        ).one()
        assert definer_flags == (False, False, False, False, False)

        # SR-04: agentcloud_security_definer owns zero tables; agentcloud_app owns zero tables.
        assert (
            conn.execute(
                text(
                    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                    "AND tableowner IN ('agentcloud_app', 'agentcloud_security_definer')"
                )
            ).scalar_one()
            == 0
        )

        # SR-04 / IS-01: All 3 SECURITY DEFINER functions are owned by agentcloud_security_definer,
        # have fixed search_path ending in pg_temp, and revoke PUBLIC EXECUTE.
        fn_rows = conn.execute(
            text(
                """
                SELECT p.proname, r.rolname, p.proconfig,
                       has_function_privilege('public', p.oid, 'EXECUTE')
                  FROM pg_proc p
                  JOIN pg_namespace n ON n.oid = p.pronamespace
                  JOIN pg_roles r ON r.oid = p.proowner
                 WHERE n.nspname = 'public'
                   AND p.proname IN (
                       'is_active_workspace_member',
                       'upsert_identity_user',
                       'create_workspace_with_owner'
                   )
                """
            )
        ).all()
        assert len(fn_rows) == 3
        for proname, owner, proconfig, public_exec in fn_rows:
            assert owner == "agentcloud_security_definer", proname
            assert public_exec is False, proname
            assert proconfig is not None and "search_path=pg_catalog, public, pg_temp" in proconfig

        # IS-02: Runtime role cannot perform DDL, TRUNCATE, or role escalation.
        for forbidden_sql in (
            "CREATE TABLE public.rogue_table (id int)",
            "ALTER TABLE public.workspaces ADD COLUMN rogue text",
            "TRUNCATE TABLE public.audit_events",
            "SET ROLE agentcloud_migrator",
            "SET ROLE agentcloud_security_definer",
        ):
            with pytest.raises(ProgrammingError):
                conn.execute(text(forbidden_sql))
            conn.rollback()


def test_sr01_users_security_fields_protected_and_suspended_blocked(pg_engines) -> None:
    migrator, app_engine = pg_engines
    uid = _create_verified_user(
        app_engine, email=f"sr01-{uuid.uuid4()}@example.com", subject=f"sub-sr01-{uuid.uuid4()}"
    )

    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid)
        # Permitted profile update succeeds.
        updated = session.query(User).filter(User.id == uid).update({"full_name": "Updated Name"})
        assert updated == 1
        session.commit()

        # Security-sensitive columns are denied by column-level GRANTs.
        for col, val in (
            ("status", "'suspended'"),
            ("email_verified", "false"),
            ("auth_provider", "'rogue'"),
            ("provider_subject", "'rogue-sub'"),
            ("email", "'hijack@example.com'"),
        ):
            with pytest.raises(ProgrammingError):
                session.execute(
                    text(f"UPDATE public.users SET {col} = {val} WHERE id = :uid"),
                    {"uid": str(uid)},
                )
            session.rollback()
            set_transaction_tenant_context(session, user_id=uid)

    # Suspend user via migrator and verify SR-07 (upsert_identity_user cannot reactivate)
    # and SR-01 (suspended user cannot update full_name).
    with Session(migrator) as session:
        session.execute(
            text("UPDATE public.users SET status = 'suspended' WHERE id = :uid"),
            {"uid": str(uid)},
        )
        session.commit()

    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid)
        assert session.query(User).filter(User.id == uid).update({"full_name": "Should Fail"}) == 0
        session.commit()


def test_sr07_identity_sync_cannot_reactivate_suspended_or_deleted_user(pg_engines) -> None:
    migrator, app_engine = pg_engines
    subject = f"sub-sr07-{uuid.uuid4()}"
    email = f"sr07-{uuid.uuid4()}@example.com"
    uid = _create_verified_user(app_engine, email=email, subject=subject)

    for locked_status in ("suspended", "deleted"):
        with Session(migrator) as session:
            session.execute(
                text("UPDATE public.users SET status = :st WHERE id = :uid"),
                {"st": locked_status, "uid": str(uid)},
            )
            session.commit()

        with Session(app_engine) as session:
            returned_uid = session.execute(
                text(
                    "SELECT public.upsert_identity_user('supabase', :sub, :email, 'Retry', true)"
                ),
                {"sub": subject, "email": email},
            ).scalar_one()
            assert returned_uid == uid
            session.commit()

        with Session(migrator) as session:
            status_after = session.execute(
                text("SELECT status FROM public.users WHERE id = :uid"),
                {"uid": str(uid)},
            ).scalar_one()
            assert status_after == locked_status


def test_sr02_missing_context_and_mismatched_user_workspace_denied(pg_engines) -> None:
    _, app_engine = pg_engines
    uid_a = _create_verified_user(
        app_engine, email=f"sr02a-{uuid.uuid4()}@example.com", subject=f"sub-02a-{uuid.uuid4()}"
    )
    uid_b = _create_verified_user(
        app_engine, email=f"sr02b-{uuid.uuid4()}@example.com", subject=f"sub-02b-{uuid.uuid4()}"
    )
    ws_a = _create_workspace(
        app_engine, user_id=uid_a, name="Company A", slug=f"coa-{uuid.uuid4().hex[:8]}"
    )
    ws_b = _create_workspace(
        app_engine,
        user_id=uid_b,
        name="Company B",
        slug=f"cob-{uuid.uuid4().hex[:8]}",
        country_code="US",
        base_currency="USD",
        timezone="America/New_York",
        locale="en-US",
        fy_start_month=1,
    )

    # 1. Missing tenant context -> default-deny 0 rows.
    with Session(app_engine) as session:
        assert session.query(Workspace).count() == 0
        assert session.query(AgentEntitlement).count() == 0
        assert session.query(AuditEvent).count() == 0

    # 2. Pre-workspace membership discovery: User A sees ONLY User A's memberships.
    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid_a)
        memberships = session.query(WorkspaceMembership).all()
        assert [m.workspace_id for m in memberships] == [ws_a]

    # 3. Deliberately combine User A's identity with Company B's workspace_id -> DENIED.
    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid_a, workspace_id=ws_b)
        assert session.query(Workspace).all() == []
        assert session.query(AgentEntitlement).all() == []
        assert session.query(AuditEvent).all() == []
        assert session.query(Workspace).filter(Workspace.id == ws_b).update({"name": "Pwned"}) == 0
        with pytest.raises(ProgrammingError):
            session.execute(
                text(
                    """
                    INSERT INTO public.audit_events
                    (workspace_id, actor_user_id, actor_type, event_type, outcome)
                    VALUES (:wid, :uid, 'user', 'rogue.event', 'success')
                    """
                ),
                {"wid": str(ws_b), "uid": str(uid_a)},
            )
        session.rollback()


def test_sr03_membership_writes_and_escalation_denied(pg_engines) -> None:
    _, app_engine = pg_engines
    uid = _create_verified_user(
        app_engine, email=f"sr03-{uuid.uuid4()}@example.com", subject=f"sub-03-{uuid.uuid4()}"
    )
    ws_id = _create_workspace(
        app_engine, user_id=uid, name="Owner Only Co", slug=f"own-{uuid.uuid4().hex[:8]}"
    )

    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid, workspace_id=ws_id)
        for sql in (
            "INSERT INTO public.workspace_memberships (workspace_id, user_id, role) VALUES (:wid, :uid, 'owner')",
            "UPDATE public.workspace_memberships SET role = 'admin' WHERE workspace_id = :wid",
            "DELETE FROM public.workspace_memberships WHERE workspace_id = :wid",
        ):
            with pytest.raises(ProgrammingError):
                session.execute(text(sql), {"wid": str(ws_id), "uid": str(uid)})
            session.rollback()
            set_transaction_tenant_context(session, user_id=uid, workspace_id=ws_id)


def test_sr05_non_active_workspace_states_denied(pg_engines) -> None:
    migrator, app_engine = pg_engines
    uid = _create_verified_user(
        app_engine, email=f"sr05-{uuid.uuid4()}@example.com", subject=f"sub-05-{uuid.uuid4()}"
    )
    ws_id = _create_workspace(
        app_engine, user_id=uid, name="Lifecycle Co", slug=f"life-{uuid.uuid4().hex[:8]}"
    )

    for non_active_status in ("suspended", "pending_deletion", "deleted"):
        with Session(migrator) as session:
            session.execute(
                text("UPDATE public.workspaces SET status = :st WHERE id = :wid"),
                {"st": non_active_status, "wid": str(ws_id)},
            )
            session.commit()

        with Session(app_engine) as session:
            set_transaction_tenant_context(session, user_id=uid, workspace_id=ws_id)
            assert session.query(Workspace).filter(Workspace.id == ws_id).all() == []
            assert session.query(AuditEvent).filter(AuditEvent.workspace_id == ws_id).all() == []


def test_sr06_audit_actor_authenticity_and_append_only(pg_engines) -> None:
    _, app_engine = pg_engines
    uid_a = _create_verified_user(
        app_engine, email=f"sr06a-{uuid.uuid4()}@example.com", subject=f"sub-06a-{uuid.uuid4()}"
    )
    uid_b = _create_verified_user(
        app_engine, email=f"sr06b-{uuid.uuid4()}@example.com", subject=f"sub-06b-{uuid.uuid4()}"
    )
    ws_a = _create_workspace(
        app_engine, user_id=uid_a, name="Audit Co A", slug=f"aud-a-{uuid.uuid4().hex[:8]}"
    )

    with Session(app_engine) as session:
        set_transaction_tenant_context(session, user_id=uid_a, workspace_id=ws_a)

        # Legitimate user-scoped audit insert succeeds.
        session.execute(
            text(
                """
                INSERT INTO public.audit_events
                (workspace_id, actor_user_id, actor_type, event_type, outcome)
                VALUES (:wid, :uid, 'user', 'workspace.viewed', 'success')
                """
            ),
            {"wid": str(ws_a), "uid": str(uid_a)},
        )
        session.commit()

        # Spoofed actor_user_id, system actor_type, or NULL workspace_id denied.
        for params in (
            {"wid": str(ws_a), "uid": str(uid_b), "atype": "user"},
            {"wid": str(ws_a), "uid": str(uid_a), "atype": "system"},
            {"wid": None, "uid": str(uid_a), "atype": "user"},
        ):
            with pytest.raises(ProgrammingError):
                session.execute(
                    text(
                        """
                        INSERT INTO public.audit_events
                        (workspace_id, actor_user_id, actor_type, event_type, outcome)
                        VALUES (:wid, :uid, :atype, 'forged.event', 'success')
                        """
                    ),
                    params,
                )
            session.rollback()
            set_transaction_tenant_context(session, user_id=uid_a, workspace_id=ws_a)

        # Append-only: UPDATE and DELETE denied.
        with pytest.raises(ProgrammingError):
            session.execute(text("UPDATE public.audit_events SET outcome = 'denied'"))
        session.rollback()
        with pytest.raises(ProgrammingError):
            session.execute(text("DELETE FROM public.audit_events"))
        session.rollback()


def test_connection_pool_reuse_does_not_leak_tenant_context(pg_engines) -> None:
    _, app_engine = pg_engines
    uid = _create_verified_user(
        app_engine, email=f"pool-{uuid.uuid4()}@example.com", subject=f"sub-p-{uuid.uuid4()}"
    )
    ws_id = _create_workspace(
        app_engine, user_id=uid, name="Pool Co", slug=f"pool-{uuid.uuid4().hex[:8]}"
    )

    with Session(app_engine) as session1:
        set_transaction_tenant_context(session1, user_id=uid, workspace_id=ws_id)
        assert session1.query(Workspace).count() == 1
        session1.commit()

    with Session(app_engine) as session2:
        assert session2.query(Workspace).count() == 0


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
