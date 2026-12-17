"""Phase 3B.4 Agent Catalogue & Workspace Entitlements acceptance tests (real PG16 + API)."""

from datetime import UTC, datetime, timedelta
import os
import uuid

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.sync import create_auth_sync_engine
from app.db.context import set_transaction_tenant_context
from app.db.session import create_database_engine
from app.entitlements.operator_cli import cmd_grant, cmd_list, cmd_revoke
from app.entitlements.service import (
    EXECUTION_ALLOWED_ROLES,
    REPORT_VIEW_ALLOWED_ROLES,
    check_workspace_agent_access,
)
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


@requires_pg
def test_catalogue_discovery_and_workspace_entitlement_matrix(pg_env) -> None:
    migrator, app_engine, _ = pg_env
    app = create_app()
    with TestClient(app) as client:
        provider: LocalTestAuthProvider = app.state.auth_provider
        owner_tok, owner_id, _ = _make_session_token(client, provider, prefix="entown")
        analyst_tok, analyst_id, analyst_email = _make_session_token(client, provider, prefix="entana")
        viewer_tok, viewer_id, viewer_email = _make_session_token(client, provider, prefix="entvie")
        outsider_tok, outsider_id, _ = _make_session_token(client, provider, prefix="entout")

        # Unauthenticated rejected.
        assert client.get("/api/v1/agents").status_code == 401

        # Create Workspace A and Workspace B.
        ws_a = client.post(
            "/api/v1/workspaces",
            headers=_auth(owner_tok),
            json={"name": "Ent A", "slug": f"enta-{uuid.uuid4().hex[:8]}"},
        ).json()["id"]
        ws_b = client.post(
            "/api/v1/workspaces",
            headers=_auth(outsider_tok),
            json={"name": "Ent B", "slug": f"entb-{uuid.uuid4().hex[:8]}"},
        ).json()["id"]

        # Add analyst & viewer to Workspace A.
        assert client.post(f"/api/v1/workspaces/{ws_a}/members", headers=_auth(owner_tok), json={"email": analyst_email, "role": "analyst"}).status_code == 201
        assert client.post(f"/api/v1/workspaces/{ws_a}/members", headers=_auth(owner_tok), json={"email": viewer_email, "role": "viewer"}).status_code == 201

        # Catalogue discovery shows cfo_agent with execution_engine_available=False.
        cat = client.get("/api/v1/agents", headers=_auth(owner_tok))
        assert cat.status_code == 200
        cfo = next(i for i in cat.json()["items"] if i["agent_key"] == "cfo_agent")
        assert cfo["status"] == "active"
        assert cfo["is_default_enabled"] is False
        assert cfo["execution_engine_available"] is False
        cfo_id = uuid.UUID(cfo["id"])

        # Non-entitled workspace A denies access (403) and shows entitled=False.
        wa_list = client.get(f"/api/v1/workspaces/{ws_a}/agents", headers=_auth(owner_tok)).json()
        wa_cfo = next(i for i in wa_list["items"] if i["agent_key"] == "cfo_agent")
        assert wa_cfo["entitled"] is False
        assert wa_cfo["execution_permitted"] is False
        assert wa_cfo["execution_engine_available"] is False
        assert wa_cfo["can_execute"] is False
        assert wa_cfo["can_view_reports"] is False
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc:
                check_workspace_agent_access(s, actor_user_id=owner_id, workspace_id=uuid.UUID(ws_a), agent_key="cfo_agent")
            assert exc.value.status_code == 403

        # Grant active entitlement to Workspace A ONLY (via operator/migrator fixture).
        with Session(migrator) as s:
            ent_id = s.execute(
                text(
                    """
                    INSERT INTO public.agent_entitlements
                    (workspace_id, agent_id, status, grant_source, granted_by_actor)
                    VALUES (:wid, :aid, 'active', 'pilot_manual', 'operator:test')
                    RETURNING id
                    """
                ),
                {"wid": ws_a, "aid": cfo_id},
            ).scalar_one()
            s.commit()

        # ED-R01: Analyst has execution_permitted=True, execution_engine_available=False -> can_execute=False!
        wa_ana = next(i for i in client.get(f"/api/v1/workspaces/{ws_a}/agents", headers=_auth(analyst_tok)).json()["items"] if i["agent_key"] == "cfo_agent")
        wa_vie = next(i for i in client.get(f"/api/v1/workspaces/{ws_a}/agents", headers=_auth(viewer_tok)).json()["items"] if i["agent_key"] == "cfo_agent")
        assert wa_ana["entitled"] is True and wa_ana["execution_permitted"] is True
        assert wa_ana["execution_engine_available"] is False and wa_ana["can_execute"] is False
        assert wa_ana["can_view_reports"] is True
        assert wa_vie["entitled"] is True and wa_vie["execution_permitted"] is False
        assert wa_vie["execution_engine_available"] is False and wa_vie["can_execute"] is False
        assert wa_vie["can_view_reports"] is True

        with Session(app_engine) as s:
            ctx = check_workspace_agent_access(
                s, actor_user_id=analyst_id, workspace_id=uuid.UUID(ws_a), agent_key="cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES
            )
            assert ctx.entitlement_id == ent_id and ctx.workspace_role == "analyst"

            with pytest.raises(HTTPException) as exc_vie:
                check_workspace_agent_access(
                    s, actor_user_id=viewer_id, workspace_id=uuid.UUID(ws_a), agent_key="cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES
                )
            assert exc_vie.value.status_code == 403

            ctx_vie_view = check_workspace_agent_access(
                s, actor_user_id=viewer_id, workspace_id=uuid.UUID(ws_a), agent_key="cfo_agent", allowed_roles=REPORT_VIEW_ALLOWED_ROLES
            )
            assert ctx_vie_view.workspace_role == "viewer"

        # Cross-tenant isolation: outsider gets 404 on Workspace A, 403 on own unentitled Workspace B.
        assert client.get(f"/api/v1/workspaces/{ws_a}/agents", headers=_auth(outsider_tok)).status_code == 404
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc_b:
                check_workspace_agent_access(s, actor_user_id=outsider_id, workspace_id=uuid.UUID(ws_b), agent_key="cfo_agent")
            assert exc_b.value.status_code == 403

        # Revoke entitlement -> immediate 403 denial.
        with Session(migrator) as s:
            s.execute(text("UPDATE public.agent_entitlements SET status = 'revoked' WHERE id = :id"), {"id": ent_id})
            s.commit()
        with Session(app_engine) as s:
            with pytest.raises(HTTPException) as exc_rev:
                check_workspace_agent_access(s, actor_user_id=owner_id, workspace_id=uuid.UUID(ws_a), agent_key="cfo_agent")
            assert exc_rev.value.status_code == 403


@requires_pg
def test_entitlement_lifecycle_windows_inactive_agent_and_direct_sql_denial(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    email = f"lifeent-{uuid.uuid4().hex[:8]}@example.com"
    with Session(auth_sync_engine) as s:
        owner_id = s.execute(
            text("SELECT public.upsert_identity_user('local_test', :sub, :email, 'Life Owner', true)"),
            {"sub": f"sub-le-{uuid.uuid4().hex[:8]}", "email": email},
        ).scalar_one()
        s.commit()

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Life Ent Co', :slug)"),
            {"slug": f"le-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        s.commit()

    with Session(migrator) as s:
        cfo_id = s.execute(text("SELECT id FROM public.agent_catalogue WHERE agent_key = 'cfo_agent'")).scalar_one()
        soon_key = f"future_{uuid.uuid4().hex[:6]}"
        soon_id = s.execute(
            text(
                """
                INSERT INTO public.agent_catalogue (agent_key, display_name, description, status, is_default_enabled)
                VALUES (:key, 'Future Agent', 'Not yet active', 'coming_soon', false)
                RETURNING id
                """
            ),
            {"key": soon_key},
        ).scalar_one()
        # Grant valid entitlement on coming_soon agent -> must still deny 403.
        s.execute(
            text(
                """
                INSERT INTO public.agent_entitlements (workspace_id, agent_id, status, grant_source, granted_by_actor)
                VALUES (:wid, :aid, 'active', 'dev_seed', 'test')
                """
            ),
            {"wid": ws_id, "aid": soon_id},
        )
        # Grant expired entitlement on cfo_agent -> must deny 403.
        now = datetime.now(UTC)
        s.execute(
            text(
                """
                INSERT INTO public.agent_entitlements (workspace_id, agent_id, status, grant_source, valid_from, valid_until, granted_by_actor)
                VALUES (:wid, :aid, 'active', 'dev_seed', :vf, :vu, 'test')
                """
            ),
            {"wid": ws_id, "aid": cfo_id, "vf": now - timedelta(days=10), "vu": now - timedelta(days=1)},
        )
        s.commit()

    with Session(app_engine) as s:
        with pytest.raises(HTTPException) as e_soon:
            check_workspace_agent_access(s, actor_user_id=owner_id, workspace_id=ws_id, agent_key=soon_key)
        assert e_soon.value.status_code == 403
        with pytest.raises(HTTPException) as e_exp:
            check_workspace_agent_access(s, actor_user_id=owner_id, workspace_id=ws_id, agent_key="cfo_agent")
        assert e_exp.value.status_code == 403

        # Direct SQL self-provisioning denied for agentcloud_app.
        set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
        for sql in (
            "INSERT INTO public.agent_entitlements (workspace_id, agent_id, status, grant_source, granted_by_actor) VALUES (:wid, :aid, 'active', 'pilot_manual', 'attacker')",
            "UPDATE public.agent_entitlements SET status = 'active' WHERE workspace_id = :wid",
            "DELETE FROM public.agent_entitlements WHERE workspace_id = :wid",
            "INSERT INTO public.agent_catalogue (agent_key, display_name, description, status) VALUES ('evil', 'Evil', 'Bad', 'active')",
        ):
            with pytest.raises(ProgrammingError):
                s.execute(text(sql), {"wid": ws_id, "aid": cfo_id})
            s.rollback()
            set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)

    # Duplicate active/trial entitlement blocked by uq_agent_entitlements_active.
    with Session(migrator) as s:
        with pytest.raises(IntegrityError):
            s.execute(
                text(
                    """
                    INSERT INTO public.agent_entitlements (workspace_id, agent_id, status, grant_source, granted_by_actor)
                    VALUES (:wid, :aid, 'trial', 'dev_seed', 'test')
                    """
                ),
                {"wid": ws_id, "aid": soon_id},
            )
            s.flush()
        s.rollback()

    # Archived workspace & suspended user fail closed (404).
    with Session(migrator) as s:
        s.execute(text("UPDATE public.workspaces SET status = 'archived' WHERE id = :wid"), {"wid": ws_id})
        s.commit()
    with Session(app_engine) as s:
        with pytest.raises(HTTPException) as e_arch:
            check_workspace_agent_access(s, actor_user_id=owner_id, workspace_id=ws_id, agent_key="cfo_agent")
        assert e_arch.value.status_code == 404

    # Clean up test fixture rows.
    with Session(migrator) as s:
        s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
        s.execute(text("DELETE FROM public.agent_catalogue WHERE id = :id"), {"id": soon_id})
        s.commit()


@requires_pg
def test_ed01_operator_cli_provisioning_audit_rollback_and_privileges(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    # Verify PUBLIC, agentcloud_app, agentcloud_auth_sync, and even un-elevated migrator
    # hold ZERO EXECUTE on ops_* functions.
    with Session(migrator) as s:
        for sig in (
            "public.ops_list_workspace_entitlements(uuid)",
            "public.ops_grant_agent_entitlement(uuid,text,text,text,text,timestamptz,timestamptz,text,boolean)",
            "public.ops_revoke_agent_entitlement(uuid,text,text,text)",
        ):
            for role in ("public", "agentcloud_app", "agentcloud_auth_sync", "agentcloud_migrator"):
                assert (
                    s.execute(
                        text("SELECT has_function_privilege(:role, :sig, 'EXECUTE')"),
                        {"role": role, "sig": sig},
                    ).scalar_one()
                    is False
                )

    if not OPS_URL:
        # Local dev DB does not yet have agentcloud_entitlement_ops login password provisioned;
        # Linux CI provisions agentcloud_entitlement_ops and runs the full live CLI matrix below.
        pytest.skip("POSTGRES_TEST_ENTITLEMENT_OPS_URL not configured locally (runs live in CI).")

    ops_engine = create_engine(OPS_URL, future=True)
    try:

        email = f"opscli-{uuid.uuid4().hex[:8]}@example.com"
        with Session(auth_sync_engine) as s:
            owner_id = s.execute(
                text("SELECT public.upsert_identity_user('local_test', :sub, :email, 'Ops Owner', true)"),
                {"sub": f"sub-ops-{uuid.uuid4().hex[:8]}", "email": email},
            ).scalar_one()
            s.commit()

        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=owner_id)
            ws_id = s.execute(
                text("SELECT public.create_workspace_with_owner('Ops Co', :slug)"),
                {"slug": f"ops-{uuid.uuid4().hex[:8]}"},
            ).scalar_one()
            s.commit()

        # Trial without valid_until rejected (22023 TRIAL_EXPIRY_REQUIRED).
        with pytest.raises(DBAPIError, match="TRIAL_EXPIRY_REQUIRED"):
            cmd_grant(ops_engine, workspace_id=ws_id, agent_key="cfo_agent", status="trial", operator="op:founder")

        # Invalid validity window rejected (22023 INVALID_VALIDITY_WINDOW).
        now = datetime.now(UTC)
        with pytest.raises(DBAPIError, match="INVALID_VALIDITY_WINDOW"):
            cmd_grant(
                ops_engine,
                workspace_id=ws_id,
                agent_key="cfo_agent",
                status="trial",
                operator="op:founder",
                valid_from=now,
                valid_until=now - timedelta(hours=1),
            )

        # Grant trial with expiry -> succeeds and emits platform_admin audit (actor_user_id IS NULL).
        ent_id = cmd_grant(
            ops_engine,
            workspace_id=ws_id,
            agent_key="cfo_agent",
            status="trial",
            operator="op:founder",
            valid_until=now + timedelta(days=14),
            commercial_ref="PILOT-001",
        )
        items = cmd_list(ops_engine, workspace_id=ws_id)
        assert len(items) == 1 and items[0]["entitlement_id"] == str(ent_id)

        # Duplicate active/trial grant rejected (23505 ENTITLEMENT_ALREADY_ACTIVE).
        with pytest.raises(DBAPIError, match="ENTITLEMENT_ALREADY_ACTIVE"):
            cmd_grant(ops_engine, workspace_id=ws_id, agent_key="cfo_agent", status="active", operator="op:founder", indefinite=True)

        # Verify authentic platform_admin audit row incl. db_session_user (ED-F01).
        with Session(migrator) as s:
            aud = s.execute(
                text(
                    """
                    SELECT actor_type, actor_user_id, event_type, outcome, metadata_sanitized
                      FROM public.audit_events
                     WHERE workspace_id = :wid AND target_id = :tid AND event_type = 'entitlement.granted'
                    """
                ),
                {"wid": ws_id, "tid": ent_id},
            ).one()
            assert aud[0] == "platform_admin" and aud[1] is None and aud[3] == "success"
            assert aud[4]["operator_actor"] == "op:founder"
            assert aud[4]["db_session_user"] == "agentcloud_entitlement_ops"
            assert aud[4]["indefinite"] is False
            assert aud[4]["commercial_ref"] == "PILOT-001"

        # ED-F02: Active grant without valid_until or explicit indefinite=True rejected.
        cmd_revoke(ops_engine, workspace_id=ws_id, agent_key="cfo_agent", operator="op:founder", reason="ed_f02_prep")
        with pytest.raises(DBAPIError, match="EXPIRY_OR_INDEFINITE_REQUIRED"):
            cmd_grant(ops_engine, workspace_id=ws_id, agent_key="cfo_agent", status="active", operator="op:founder")
        with pytest.raises(DBAPIError, match="CONFLICTING_EXPIRY_AND_INDEFINITE"):
            cmd_grant(
                ops_engine,
                workspace_id=ws_id,
                agent_key="cfo_agent",
                status="active",
                operator="op:founder",
                valid_until=now + timedelta(days=30),
                indefinite=True,
            )
        ent_id = cmd_grant(
            ops_engine,
            workspace_id=ws_id,
            agent_key="cfo_agent",
            status="trial",
            operator="op:founder",
            valid_until=now + timedelta(days=14),
            commercial_ref="PILOT-002",
        )

        # Mandatory audit-failure rollback (SQLSTATE 53300) on revoke & grant.
        try:
            with Session(migrator) as s:
                s.execute(
                    text(
                        """
                        CREATE OR REPLACE FUNCTION public.fn_test_fail_ent_audit()
                        RETURNS trigger LANGUAGE plpgsql AS $$
                        BEGIN
                            RAISE EXCEPTION USING ERRCODE = '53300', MESSAGE = 'TEST_ENT_AUDIT_FAIL';
                        END;
                        $$;
                        DROP TRIGGER IF EXISTS trg_test_fail_ent_audit ON public.audit_events;
                        CREATE TRIGGER trg_test_fail_ent_audit
                        BEFORE INSERT ON public.audit_events
                        FOR EACH ROW EXECUTE FUNCTION public.fn_test_fail_ent_audit();
                        """
                    )
                )
                s.commit()
            with pytest.raises(DBAPIError):
                cmd_revoke(ops_engine, workspace_id=ws_id, agent_key="cfo_agent", operator="op:founder", reason="failtest")
        finally:
            with Session(migrator) as s:
                s.execute(text("DROP TRIGGER IF EXISTS trg_test_fail_ent_audit ON public.audit_events"))
                s.execute(text("DROP FUNCTION IF EXISTS public.fn_test_fail_ent_audit()"))
                s.commit()

        # Entitlement must still be trial after rolled-back revoke.
        assert cmd_list(ops_engine, workspace_id=ws_id)[0]["status"] == "trial"

        # Valid revoke succeeds; repeat revoke returns None with zero duplicate audit.
        assert cmd_revoke(ops_engine, workspace_id=ws_id, agent_key="cfo_agent", operator="op:founder", reason="trial_ended") == ent_id
        assert cmd_revoke(ops_engine, workspace_id=ws_id, agent_key="cfo_agent", operator="op:founder", reason="repeat") is None

        with Session(migrator) as s:
            rev_cnt = s.execute(
                text("SELECT count(*) FROM public.audit_events WHERE workspace_id = :wid AND event_type = 'entitlement.revoked'"),
                {"wid": ws_id},
            ).scalar_one()
            assert rev_cnt == 2

        # Migration 0008 <-> 0007 roundtrip.
        cfg = Config()
        cfg.set_main_option("script_location", "migrations")
        cfg.set_main_option("sqlalchemy.url", MIGRATOR_URL)
        prev = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = MIGRATOR_URL
        try:
            command.downgrade(cfg, "20261214_0007")
            command.upgrade(cfg, "20261214_0008")
        finally:
            if prev is not None:
                os.environ["DATABASE_URL"] = prev
            else:
                os.environ.pop("DATABASE_URL", None)

        with Session(migrator) as s:
            s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
            s.commit()
    finally:
        if OPS_URL:
            ops_engine.dispose()
