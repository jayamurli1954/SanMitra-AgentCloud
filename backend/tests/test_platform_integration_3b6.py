"""Phase 3B.6 End-to-End Platform Integration & remaining ED-F03/ON-R03 acceptance tests."""

from datetime import UTC, datetime, timedelta
import os
import threading
import uuid

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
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
from app.entitlements.service import EXECUTION_ALLOWED_ROLES, check_workspace_agent_access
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


def _capture_full_catalogue(migrator) -> dict:
    """Capture full security catalogue incl. column privileges, ops_* EXECUTE, schema privs, and role attrs."""
    with Session(migrator) as s:
        table_grants = [
            tuple(r)
            for r in s.execute(
                text(
                    """
                    SELECT table_name, grantee, privilege_type
                    FROM information_schema.role_table_grants
                    WHERE table_schema = 'public'
                      AND grantee LIKE 'agentcloud_%'
                    ORDER BY table_name, grantee, privilege_type
                    """
                )
            ).all()
        ]
        col_grants = [
            tuple(r)
            for r in s.execute(
                text(
                    """
                    SELECT table_name, grantee, column_name, privilege_type
                    FROM information_schema.column_privileges
                    WHERE table_schema = 'public'
                      AND grantee LIKE 'agentcloud_%'
                      AND privilege_type = 'UPDATE'
                    ORDER BY table_name, grantee, column_name
                    """
                )
            ).all()
        ]
        functions = [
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
        schema_privs = [
            tuple(r)
            for r in s.execute(
                text(
                    """
                    SELECT r.rolname,
                           pg_catalog.has_schema_privilege(r.rolname, 'public', 'USAGE'),
                           pg_catalog.has_schema_privilege(r.rolname, 'public', 'CREATE')
                    FROM pg_catalog.pg_roles AS r
                    WHERE r.rolname LIKE 'agentcloud_%'
                    ORDER BY r.rolname
                    """
                )
            ).all()
        ]
        role_attrs = [
            tuple(r)
            for r in s.execute(
                text(
                    """
                    SELECT rolname, rolsuper, rolcanlogin, rolbypassrls, rolcreaterole, rolcreatedb
                    FROM pg_catalog.pg_roles
                    WHERE rolname LIKE 'agentcloud_%'
                    ORDER BY rolname
                    """
                )
            ).all()
        ]
    return {
        "table_grants": table_grants,
        "col_grants": col_grants,
        "functions": functions,
        "policies": policies,
        "schema_privs": schema_privs,
        "role_attrs": role_attrs,
    }


@requires_pg
def test_e2e_12_step_customer_journey_and_concurrent_grant_revoke(pg_env) -> None:
    if not OPS_URL:
        pytest.skip("POSTGRES_TEST_ENTITLEMENT_OPS_URL not configured locally (runs live in CI).")

    migrator, app_engine, _ = pg_env
    ops_engine = create_engine(OPS_URL, future=True)
    app = create_app()
    try:
        with TestClient(app) as client:
            provider: LocalTestAuthProvider = app.state.auth_provider

            # 1-2. Authenticate & establish active session.
            owner_tok, owner_id, _ = _make_session_token(client, provider, prefix="e2eown")
            viewer_tok, viewer_id, viewer_email = _make_session_token(client, provider, prefix="e2evie")
            assert client.get("/api/v1/auth/me", headers=_auth(owner_tok)).status_code == 200

            # 3. Initial onboarding status -> workspace_required.
            assert client.get("/api/v1/onboarding/status", headers=_auth(owner_tok)).json()["stage"] == "workspace_required"

            # 4. Create workspace via onboarding endpoint (201, pending_entitlement).
            slug = f"e2e-{uuid.uuid4().hex[:8]}"
            ws_resp = client.post(
                "/api/v1/onboarding/workspace",
                headers=_auth(owner_tok),
                json={"name": "E2E Pilot Co", "slug": slug},
            )
            assert ws_resp.status_code == 201 and ws_resp.json()["stage"] == "pending_entitlement"
            ws_id = ws_resp.json()["workspace"]["id"]

            # 5. Discover agents (CFO execution engine NOT live).
            cat = client.get("/api/v1/agents", headers=_auth(owner_tok)).json()["items"]
            cfo_cat = next(i for i in cat if i["agent_key"] == "cfo_agent")
            assert cfo_cat["execution_engine_available"] is False

            # 6. Confirm zero automatic entitlement.
            with Session(app_engine) as s:
                with pytest.raises(HTTPException) as exc:
                    check_workspace_agent_access(s, actor_user_id=owner_id, workspace_id=uuid.UUID(ws_id), agent_key="cfo_agent")
                assert exc.value.status_code == 403

            # 7. Add viewer member.
            assert client.post(f"/api/v1/workspaces/{ws_id}/members", headers=_auth(owner_tok), json={"email": viewer_email, "role": "viewer"}).status_code == 201

            # 8. Provision controlled trial entitlement via dedicated agentcloud_entitlement_ops CLI.
            ent_id = cmd_grant(
                ops_engine,
                workspace_id=uuid.UUID(ws_id),
                agent_key="cfo_agent",
                status="trial",
                operator="op:founder",
                valid_until=datetime.now(UTC) + timedelta(days=14),
                commercial_ref="E2E-PILOT",
            )
            assert ent_id is not None

            # 9-10. Verify onboarding stage transitions and viewer vs owner execution permission split.
            st_own = client.get("/api/v1/onboarding/status", headers=_auth(owner_tok)).json()
            assert st_own["stage"] == "ready_for_agent_setup" and st_own["cfo_execution_engine_available"] is False
            cfo_own = next(a for a in st_own["workspaces"][0]["agents"] if a["agent_key"] == "cfo_agent")
            assert cfo_own["entitled"] is True and cfo_own["execution_permitted"] is True and cfo_own["can_execute"] is False

            st_vie = client.get("/api/v1/onboarding/status", headers=_auth(viewer_tok)).json()
            cfo_vie = next(a for a in st_vie["workspaces"][0]["agents"] if a["agent_key"] == "cfo_agent")
            assert cfo_vie["entitled"] is True and cfo_vie["execution_permitted"] is False and cfo_vie["can_execute"] is False

            with Session(app_engine) as s:
                with pytest.raises(HTTPException) as exc_v:
                    check_workspace_agent_access(
                        s, actor_user_id=viewer_id, workspace_id=uuid.UUID(ws_id), agent_key="cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES
                    )
                assert exc_v.value.status_code == 403

            # 11. Revoke entitlement -> immediate 403 denial.
            assert cmd_revoke(ops_engine, workspace_id=uuid.UUID(ws_id), agent_key="cfo_agent", operator="op:founder", reason="e2e_done") == ent_id
            with Session(app_engine) as s:
                with pytest.raises(HTTPException) as exc_r:
                    check_workspace_agent_access(s, actor_user_id=owner_id, workspace_id=uuid.UUID(ws_id), agent_key="cfo_agent")
                assert exc_r.value.status_code == 403

            # ED-F03 / ON-R03: Concurrent grant/revoke race terminates cleanly with consistent final state.
            barrier = threading.Barrier(2)
            race_outcomes: list[str] = []
            lk = threading.Lock()

            def _do_grant():
                e = create_engine(OPS_URL, future=True)
                try:
                    barrier.wait(timeout=10)
                    cmd_grant(e, workspace_id=uuid.UUID(ws_id), agent_key="cfo_agent", status="active", operator="op:founder", indefinite=True)
                    with lk:
                        race_outcomes.append("grant_ok")
                except DBAPIError:
                    with lk:
                        race_outcomes.append("grant_err")
                finally:
                    e.dispose()

            def _do_revoke():
                e = create_engine(OPS_URL, future=True)
                try:
                    barrier.wait(timeout=10)
                    cmd_revoke(e, workspace_id=uuid.UUID(ws_id), agent_key="cfo_agent", operator="op:founder", reason="race")
                    with lk:
                        race_outcomes.append("revoke_ok")
                except DBAPIError:
                    with lk:
                        race_outcomes.append("revoke_err")
                finally:
                    e.dispose()

            t1 = threading.Thread(target=_do_grant)
            t2 = threading.Thread(target=_do_revoke)
            t1.start()
            t2.start()
            t1.join(timeout=15)
            t2.join(timeout=15)
            assert not t1.is_alive() and not t2.is_alive()
            assert "grant_ok" in race_outcomes and "revoke_ok" in race_outcomes
            # Final state must be either 0 or 1 active entitlement (never >1).
            active_rows = [r for r in cmd_list(ops_engine, workspace_id=uuid.UUID(ws_id)) if r["status"] in ("trial", "active")]
            assert len(active_rows) <= 1

            # 12. Logout -> session revoked -> subsequent onboarding request returns 401.
            assert client.post("/api/v1/auth/logout", headers=_auth(owner_tok)).status_code == 200
            assert client.get("/api/v1/onboarding/status", headers=_auth(owner_tok)).status_code == 401

            with Session(migrator) as s:
                s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
                s.commit()
    finally:
        ops_engine.dispose()


@requires_pg
def test_onr03_exact_original_0007_catalogue_restoration(pg_env) -> None:
    migrator, _, _ = pg_env
    cfg = Config()
    cfg.set_main_option("script_location", "migrations")
    cfg.set_main_option("sqlalchemy.url", MIGRATOR_URL)
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = MIGRATOR_URL
    try:
        # Establish clean 0007 baseline first, capture all 6 full catalogue sections.
        command.downgrade(cfg, "20261214_0007")
        baseline_0007 = _capture_full_catalogue(migrator)

        command.upgrade(cfg, "20261214_0008")
        upgraded_0008 = _capture_full_catalogue(migrator)
        assert upgraded_0008 != baseline_0007

        command.downgrade(cfg, "20261214_0007")
        restored_0007 = _capture_full_catalogue(migrator)
        assert restored_0007 == baseline_0007

        command.upgrade(cfg, "20261214_0008")
        reupgraded_0008 = _capture_full_catalogue(migrator)
        assert reupgraded_0008 == upgraded_0008
    finally:
        command.upgrade(cfg, "head")
        if prev is not None:
            os.environ["DATABASE_URL"] = prev
        else:
            os.environ.pop("DATABASE_URL", None)
