"""Phase 3B.5 Customer Onboarding & ED-F03 residual entitlement provisioning tests (real PG16 + API)."""

from datetime import UTC, datetime, timedelta
import os
import threading
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.sync import create_auth_sync_engine
from app.db.context import set_transaction_tenant_context
from app.db.session import create_database_engine
from app.entitlements.operator_cli import cmd_grant, cmd_list, cmd_revoke
from app.main import create_app

MIGRATOR_URL = os.getenv("POSTGRES_TEST_MIGRATOR_URL")
APP_URL = os.getenv("POSTGRES_TEST_APP_URL")
AUTH_SYNC_URL = os.getenv("POSTGRES_TEST_AUTH_SYNC_URL")
OPS_URL = os.getenv("POSTGRES_TEST_ENTITLEMENT_OPS_URL")

# CI-03: Fail if running in CI with missing database configuration
if os.getenv("CI") == "true" and not (MIGRATOR_URL and APP_URL and AUTH_SYNC_URL):
    raise RuntimeError(
        "CI=true requires POSTGRES_TEST_MIGRATOR_URL, POSTGRES_TEST_APP_URL, and "
        "POSTGRES_TEST_AUTH_SYNC_URL; PostgreSQL tests must not be skipped in CI."
    )

requires_pg = pytest.mark.skipif(
    not (MIGRATOR_URL and APP_URL and AUTH_SYNC_URL),
    reason="PostgreSQL test URLs not configured.",
)


@pytest.fixture
def pg_env(monkeypatch: pytest.MonkeyPatch):
    assert MIGRATOR_URL and APP_URL and AUTH_SYNC_URL
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_PROVIDER", "local_test")
    monkeypatch.setenv("DATABASE_URL", APP_URL)
    monkeypatch.setenv("AUTH_SYNC_DATABASE_URL", AUTH_SYNC_URL)

    migrator = create_engine(MIGRATOR_URL, future=True)
    app_engine = create_database_engine(APP_URL, environment="test")
    auth_sync_engine = create_auth_sync_engine(AUTH_SYNC_URL, environment="test")
    try:
        yield migrator, app_engine, auth_sync_engine
    finally:
        app_engine.dispose()
        auth_sync_engine.dispose()
        migrator.dispose()


def _make_session_token(
    client: TestClient, provider: LocalTestAuthProvider, *, prefix: str
) -> tuple[str, uuid.UUID, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"
    sub = f"sub-{prefix}-{uuid.uuid4().hex[:8]}"
    sid = f"sid-{prefix}-{uuid.uuid4().hex[:8]}"
    tok = provider.mint_test_token(
        subject=sub, email=email, email_confirmed=True, session_id=sid, full_name=f"{prefix.title()} User"
    )
    resp = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok}"})
    assert resp.status_code == 200, resp.text
    return tok, uuid.UUID(resp.json()["user"]["id"]), email


def _auth(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def _capture_0008_catalogue(migrator) -> dict:
    with Session(migrator) as s:
        funcs = [
            tuple(r)
            for r in s.execute(
                text(
                    """
                    SELECT p.proname,
                           pg_catalog.pg_get_function_identity_arguments(p.oid),
                           pg_catalog.pg_get_userbyid(p.proowner),
                           p.prosecdef,
                           p.proconfig,
                           pg_catalog.md5(p.prosrc),
                           pg_catalog.has_function_privilege('public', p.oid, 'EXECUTE'),
                           pg_catalog.has_function_privilege('agentcloud_app', p.oid, 'EXECUTE'),
                           pg_catalog.has_function_privilege('agentcloud_auth_sync', p.oid, 'EXECUTE')
                    FROM pg_catalog.pg_proc AS p
                    JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public'
                      AND pg_catalog.pg_get_userbyid(p.proowner) = 'agentcloud_security_definer'
                    ORDER BY p.proname, pg_catalog.pg_get_function_identity_arguments(p.oid)
                    """
                )
            ).all()
        ]
        policies = [
            (r[0], r[1], r[2], tuple(r[3]), r[4], r[5])
            for r in s.execute(
                text(
                    """
                    SELECT tablename, policyname, cmd, roles, qual, with_check
                    FROM pg_catalog.pg_policies
                    WHERE schemaname = 'public'
                    ORDER BY tablename, policyname
                    """
                )
            ).all()
        ]
        grants = [
            tuple(r)
            for r in s.execute(
                text(
                    """
                    SELECT table_name, grantee, privilege_type
                    FROM information_schema.role_table_grants
                    WHERE table_schema = 'public'
                      AND table_name IN ('agent_catalogue', 'agent_entitlements')
                      AND grantee IN ('agentcloud_app', 'agentcloud_auth_sync', 'agentcloud_security_definer')
                    ORDER BY table_name, grantee, privilege_type
                    """
                )
            ).all()
        ]
    return {"funcs": funcs, "policies": policies, "grants": grants}


@requires_pg
def test_onboarding_end_to_end_idempotency_and_entitlement_states(pg_env) -> None:
    migrator, _, _ = pg_env
    app = create_app()
    with TestClient(app) as client:
        provider: LocalTestAuthProvider = app.state.auth_provider
        tok_a, uid_a, _ = _make_session_token(client, provider, prefix="onba")
        tok_b, _, _ = _make_session_token(client, provider, prefix="onbb")

        # Unauthenticated rejected.
        assert client.get("/api/v1/onboarding/status").status_code == 401

        # Fresh verified customer -> workspace_required.
        st0 = client.get("/api/v1/onboarding/status", headers=_auth(tok_a))
        assert st0.status_code == 200, st0.text
        assert st0.json()["stage"] == "workspace_required"
        assert st0.json()["onboarding_complete"] is False
        assert st0.json()["cfo_execution_engine_available"] is False
        assert st0.json()["workspaces"] == []

        # Prohibited fields rejected (422).
        slug = f"onb-{uuid.uuid4().hex[:8]}"
        bad = client.post(
            "/api/v1/onboarding/workspace",
            headers=_auth(tok_a),
            json={"name": "Onb Co", "slug": slug, "owner_user_id": str(uid_a)},
        )
        assert bad.status_code == 422

        # First onboarding creation -> 201, pending_entitlement, ZERO auto-granted entitlements.
        c1 = client.post(
            "/api/v1/onboarding/workspace",
            headers=_auth(tok_a),
            json={"name": "Onb Co", "slug": slug, "country_code": "IN", "base_currency": "INR"},
        )
        assert c1.status_code == 201, c1.text
        assert c1.json()["created"] is True
        assert c1.json()["stage"] == "pending_entitlement"
        ws_id = c1.json()["workspace"]["id"]
        cfo = next(a for a in c1.json()["workspace"]["agents"] if a["agent_key"] == "cfo_agent")
        assert cfo["entitled"] is False and cfo["can_execute"] is False and cfo["execution_engine_available"] is False

        # Idempotent retry by SAME user -> 200, created=False, exact same workspace id.
        c2 = client.post(
            "/api/v1/onboarding/workspace",
            headers=_auth(tok_a),
            json={"name": "Onb Co Retry", "slug": slug},
        )
        assert c2.status_code == 200, c2.text
        assert c2.json()["created"] is False
        assert c2.json()["workspace"]["id"] == ws_id

        # Different user trying same slug -> 409 Conflict (zero tenant leakage).
        c_other = client.post(
            "/api/v1/onboarding/workspace",
            headers=_auth(tok_b),
            json={"name": "Hijack", "slug": slug},
        )
        assert c_other.status_code == 409

        # Operator grants entitlement -> onboarding status transitions to ready_for_agent_setup.
        with Session(migrator) as s:
            cfo_id = s.execute(text("SELECT id FROM public.agent_catalogue WHERE agent_key = 'cfo_agent'")).scalar_one()
            s.execute(
                text(
                    """
                    INSERT INTO public.agent_entitlements (workspace_id, agent_id, status, grant_source, granted_by_actor)
                    VALUES (:wid, :aid, 'active', 'pilot_manual', 'operator:test')
                    """
                ),
                {"wid": ws_id, "aid": cfo_id},
            )
            s.commit()

        st1 = client.get("/api/v1/onboarding/status", headers=_auth(tok_a)).json()
        assert st1["stage"] == "ready_for_agent_setup"
        assert st1["has_entitled_agent"] is True
        assert st1["onboarding_complete"] is True
        assert st1["cfo_execution_engine_available"] is False
        ws_cfo = next(a for a in st1["workspaces"][0]["agents"] if a["agent_key"] == "cfo_agent")
        assert ws_cfo["entitled"] is True and ws_cfo["execution_permitted"] is True and ws_cfo["can_execute"] is False

        # Archiving workspace hides it and returns customer to workspace_required.
        assert client.post(f"/api/v1/workspaces/{ws_id}/archive", headers=_auth(tok_a), json={"confirm": True}).status_code == 200
        st2 = client.get("/api/v1/onboarding/status", headers=_auth(tok_a)).json()
        assert st2["stage"] == "workspace_required" and st2["workspaces"] == []

        with Session(migrator) as s:
            s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
            s.commit()


@requires_pg
def test_edf03_exact_migration_0008_catalogue_restoration(pg_env) -> None:
    migrator, _, _ = pg_env
    cfg = Config()
    cfg.set_main_option("script_location", "migrations")
    cfg.set_main_option("sqlalchemy.url", MIGRATOR_URL)
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = MIGRATOR_URL
    try:
        command.downgrade(cfg, "20261214_0008")
        upgraded_0008 = _capture_0008_catalogue(migrator)
        command.downgrade(cfg, "20261214_0007")
        baseline_0007 = _capture_0008_catalogue(migrator)
        assert baseline_0007 != upgraded_0008

        command.upgrade(cfg, "20261214_0008")
        reupgraded_0008 = _capture_0008_catalogue(migrator)
        assert reupgraded_0008 == upgraded_0008
    finally:
        command.upgrade(cfg, "head")
        if prev is not None:
            os.environ["DATABASE_URL"] = prev
        else:
            os.environ.pop("DATABASE_URL", None)


@requires_pg
def test_edf03_grant_audit_rollback_indefinite_and_concurrency(pg_env) -> None:
    if not OPS_URL:
        pytest.skip("POSTGRES_TEST_ENTITLEMENT_OPS_URL not configured locally (runs live in CI).")

    migrator, app_engine, auth_sync_engine = pg_env
    ops_engine = create_engine(OPS_URL, future=True)
    try:
        email = f"edf03-{uuid.uuid4().hex[:8]}@example.com"
        with Session(auth_sync_engine) as s:
            owner_id = s.execute(
                text("SELECT public.upsert_identity_user('local_test', :sub, :email, 'EDF03 Owner', true)"),
                {"sub": f"sub-edf03-{uuid.uuid4().hex[:8]}", "email": email},
            ).scalar_one()
            s.commit()

        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=owner_id)
            ws_id = s.execute(
                text("SELECT public.create_workspace_with_owner('EDF03 Co', :slug)"),
                {"slug": f"edf03-{uuid.uuid4().hex[:8]}"},
            ).scalar_one()
            s.commit()

        # 1. Mandatory audit-failure rollback (SQLSTATE 53300) during GRANT (zero orphan entitlement!).
        try:
            with Session(migrator) as s:
                s.execute(
                    text(
                        """
                        CREATE OR REPLACE FUNCTION public.fn_test_fail_grant_audit()
                        RETURNS trigger LANGUAGE plpgsql AS $$
                        BEGIN
                            RAISE EXCEPTION USING ERRCODE = '53300', MESSAGE = 'TEST_GRANT_AUDIT_FAIL';
                        END;
                        $$;
                        DROP TRIGGER IF EXISTS trg_test_fail_grant_audit ON public.audit_events;
                        CREATE TRIGGER trg_test_fail_grant_audit
                        BEFORE INSERT ON public.audit_events
                        FOR EACH ROW EXECUTE FUNCTION public.fn_test_fail_grant_audit();
                        """
                    )
                )
                s.commit()
            with pytest.raises(DBAPIError):
                cmd_grant(
                    ops_engine,
                    workspace_id=ws_id,
                    agent_key="cfo_agent",
                    status="active",
                    operator="op:founder",
                    indefinite=True,
                )
        finally:
            with Session(migrator) as s:
                s.execute(text("DROP TRIGGER IF EXISTS trg_test_fail_grant_audit ON public.audit_events"))
                s.execute(text("DROP FUNCTION IF EXISTS public.fn_test_fail_grant_audit()"))
                s.commit()
        assert cmd_list(ops_engine, workspace_id=ws_id) == []

        # 2. Concurrent grant/grant race -> exactly 1 succeeds, 1 raises 23505 ENTITLEMENT_ALREADY_ACTIVE.
        barrier = threading.Barrier(2)
        outcomes: list[str] = []
        lk = threading.Lock()

        def _race_grant() -> None:
            e = create_engine(OPS_URL, future=True)
            try:
                barrier.wait(timeout=10)
                cmd_grant(
                    e,
                    workspace_id=ws_id,
                    agent_key="cfo_agent",
                    status="active",
                    operator="op:founder",
                    indefinite=True,
                    commercial_ref="RACE-INDEF",
                )
                with lk:
                    outcomes.append("ok")
            except DBAPIError as exc:
                orig = getattr(exc, "orig", None)
                with lk:
                    outcomes.append(str(getattr(orig, "sqlstate", "other")))
            finally:
                e.dispose()

        t1 = threading.Thread(target=_race_grant)
        t2 = threading.Thread(target=_race_grant)
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)
        assert sorted(outcomes) == ["23505", "ok"]
        items = cmd_list(ops_engine, workspace_id=ws_id)
        assert len(items) == 1 and items[0]["valid_until"] is None

        # Verify db_session_user and indefinite=True recorded authentically in audit metadata.
        with Session(migrator) as s:
            aud = s.execute(
                text(
                    """
                    SELECT actor_type, actor_user_id, metadata_sanitized
                      FROM public.audit_events
                     WHERE workspace_id = :wid AND event_type = 'entitlement.granted'
                    """
                ),
                {"wid": ws_id},
            ).one()
            assert aud[0] == "platform_admin" and aud[1] is None
            assert aud[2]["db_session_user"] == "agentcloud_entitlement_ops"
            assert aud[2]["indefinite"] is True

        # Clean up.
        assert cmd_revoke(ops_engine, workspace_id=ws_id, agent_key="cfo_agent", operator="op:founder", reason="cleanup") is not None
        with Session(migrator) as s:
            s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
            s.commit()
    finally:
        ops_engine.dispose()


@requires_pg
def test_onr01_concurrent_onboarding_idempotency_and_onr02_graceful_omission(pg_env, monkeypatch: pytest.MonkeyPatch) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    from app.onboarding import service as onb_service
    from app.workspaces.schemas import WorkspaceCreateRequest

    email = f"onr01-{uuid.uuid4().hex[:8]}@example.com"
    with Session(auth_sync_engine) as s:
        uid = s.execute(
            text("SELECT public.upsert_identity_user('local_test', :sub, :email, 'ONR01 User', true)"),
            {"sub": f"sub-onr01-{uuid.uuid4().hex[:8]}", "email": email},
        ).scalar_one()
        s.commit()

    # ON-R01: Simultaneous same-user onboarding requests with same slug -> both succeed,
    # exactly 1 created=True, 1 created=False, 1 workspace, 1 owner membership, 1 audit event.
    slug = f"onr01-{uuid.uuid4().hex[:8]}"
    payload = WorkspaceCreateRequest(name="Race Onb Co", slug=slug)
    barrier = threading.Barrier(2)
    results: list[tuple[bool, uuid.UUID]] = []
    errors: list[Exception] = []
    lk = threading.Lock()

    def _run_onb() -> None:
        eng = create_database_engine(APP_URL, environment="test")
        try:
            with Session(eng) as s:
                barrier.wait(timeout=10)
                res = onb_service.create_or_resume_onboarding_workspace(s, actor_user_id=uid, payload=payload)
                s.commit()
                with lk:
                    results.append((res.created, res.workspace.id))
        except Exception as exc:
            with lk:
                errors.append(exc)
        finally:
            eng.dispose()

    t1 = threading.Thread(target=_run_onb)
    t2 = threading.Thread(target=_run_onb)
    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)
    assert not errors, f"Unexpected concurrent onboarding errors: {errors}"
    assert len(results) == 2
    assert results[0][1] == results[1][1]
    assert sorted(r[0] for r in results) == [False, True]
    ws_id = results[0][1]

    with Session(migrator) as s:
        assert s.execute(text("SELECT count(*) FROM public.workspaces WHERE slug = :slug"), {"slug": slug}).scalar_one() == 1
        assert s.execute(text("SELECT count(*) FROM public.workspace_memberships WHERE workspace_id = :wid"), {"wid": ws_id}).scalar_one() == 1
        assert s.execute(text("SELECT count(*) FROM public.audit_events WHERE workspace_id = :wid AND event_type = 'workspace.created'"), {"wid": ws_id}).scalar_one() == 1

    # ON-R02: Workspace returning 404 during agent lookup is safely omitted without failing status.
    from fastapi import HTTPException

    def _fake_404(*args, **kwargs):
        raise HTTPException(status_code=404, detail="Workspace not found.")

    monkeypatch.setattr(onb_service, "list_workspace_agents", _fake_404)
    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=uid)
        st = onb_service.get_onboarding_status(s, actor_user_id=uid)
        assert st.stage == "workspace_required"
        assert st.workspaces == []

    with Session(migrator) as s:
        s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
        s.commit()
