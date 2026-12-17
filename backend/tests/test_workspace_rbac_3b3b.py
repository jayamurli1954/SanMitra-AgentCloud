"""Phase 3B.3B Workspace Management, RBAC, WR-B01..WR-B05 & real PG16 acceptance tests."""

import os
import threading
import time
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, ProgrammingError
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.sync import create_auth_sync_engine
from app.db.context import set_transaction_tenant_context
from app.db.session import create_database_engine
from app.main import create_app
from app.workspaces.schemas import (
    MemberAddRequest,
    MemberRoleUpdateRequest,
    WorkspaceArchiveRequest,
    WorkspaceCreateRequest,
    WorkspaceUpdateRequest,
)
from app.workspaces.service import verify_workspace_database_compatibility

MIGRATOR_URL = os.getenv("POSTGRES_TEST_MIGRATOR_URL")
APP_URL = os.getenv("POSTGRES_TEST_APP_URL")
AUTH_SYNC_URL = os.getenv("POSTGRES_TEST_AUTH_SYNC_URL")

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


# ---------------------------------------------------------------------------
# Unit tests (no DB required)
# ---------------------------------------------------------------------------


def test_unit_workspace_schema_hardening_extra_forbid() -> None:
    with pytest.raises(ValidationError):
        WorkspaceCreateRequest(name="Acme", slug="acme-co", owner_user_id=str(uuid.uuid4()))  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        WorkspaceCreateRequest(name="Acme", slug="acme-co", status="active")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        WorkspaceUpdateRequest(status="suspended")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        WorkspaceUpdateRequest()  # empty body forbidden
    with pytest.raises(ValidationError):
        WorkspaceArchiveRequest(confirm=False)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        MemberAddRequest(email="u@example.com", role="owner")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        MemberRoleUpdateRequest(role="owner")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        WorkspaceCreateRequest(name="Acme", slug="acme-co", timezone="Not/AZone")

    req = WorkspaceCreateRequest(
        name="  Acme Ltd  ", slug="  ACME-LTD ", country_code="in", base_currency="inr"
    )
    assert req.name == "Acme Ltd"
    assert req.slug == "acme-ltd"
    assert req.country_code == "IN"
    assert req.base_currency == "INR"
    assert MemberAddRequest(email="  User@Example.COM ", role="analyst").email == "user@example.com"


# ---------------------------------------------------------------------------
# Real PG16 + FastAPI fixtures
# ---------------------------------------------------------------------------


def _alembic_config(db_url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", "migrations")
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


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


def _make_user_and_token(
    client: TestClient,
    provider: LocalTestAuthProvider,
    *,
    prefix: str,
    verified: bool = True,
) -> tuple[str, uuid.UUID, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"
    sub = f"sub-{prefix}-{uuid.uuid4().hex[:8]}"
    sid = f"sid-{prefix}-{uuid.uuid4().hex[:8]}"
    token = provider.mint_test_token(
        subject=sub,
        email=email,
        email_confirmed=verified,
        session_id=sid,
        full_name=f"{prefix.title()} User",
    )
    if verified:
        resp = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200, resp.text
        return token, uuid.UUID(resp.json()["user"]["id"]), email
    return token, uuid.UUID(int=0), email


def _create_verified_user_db(auth_sync_engine, *, prefix: str, verified: bool = True) -> tuple[uuid.UUID, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"
    sub = f"sub-{prefix}-{uuid.uuid4().hex[:8]}"
    with Session(auth_sync_engine) as s:
        uid = s.execute(
            text("SELECT public.upsert_identity_user('local_test', :sub, :email, :name, :ver)"),
            {"sub": sub, "email": email, "name": f"{prefix.title()} User", "ver": verified},
        ).scalar_one()
        s.commit()
    return uid, email


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Full API RBAC + WR-B05 + Anti-Enumeration + Archival + Ownership Transfer
# ---------------------------------------------------------------------------


@requires_pg
def test_api_workspace_rbac_full_lifecycle_and_wrb05(pg_env) -> None:
    migrator, _, auth_sync_engine = pg_env
    app = create_app()
    with TestClient(app) as client:
        provider: LocalTestAuthProvider = app.state.auth_provider

        owner_tok, owner_id, owner_email = _make_user_and_token(client, provider, prefix="owner")
        admin_tok, admin_id, admin_email = _make_user_and_token(client, provider, prefix="admin")
        analyst_tok, analyst_id, analyst_email = _make_user_and_token(client, provider, prefix="analyst")
        viewer_tok, viewer_id, viewer_email = _make_user_and_token(client, provider, prefix="viewer")
        outsider_tok, _, _ = _make_user_and_token(client, provider, prefix="outsider")
        _, unverified_email = _create_verified_user_db(auth_sync_engine, prefix="unver", verified=False)

        # Unauthenticated rejected.
        assert client.get("/api/v1/workspaces").status_code == 401

        # Create workspace (prohibited field rejected 422).
        slug = f"ws-{uuid.uuid4().hex[:8]}"
        bad = client.post(
            "/api/v1/workspaces",
            headers=_auth(owner_tok),
            json={"name": "Bad Co", "slug": slug, "owner_user_id": str(outsider_tok)},
        )
        assert bad.status_code == 422

        created = client.post(
            "/api/v1/workspaces",
            headers=_auth(owner_tok),
            json={"name": "Alpha Co", "slug": slug},
        )
        assert created.status_code == 201, created.text
        ws_id = created.json()["id"]
        assert created.json()["my_role"] == "owner"

        # Duplicate slug -> 409.
        dup = client.post(
            "/api/v1/workspaces",
            headers=_auth(owner_tok),
            json={"name": "Alpha Co 2", "slug": slug},
        )
        assert dup.status_code == 409

        # Non-member sees 404 (WD-05).
        assert client.get(f"/api/v1/workspaces/{ws_id}", headers=_auth(outsider_tok)).status_code == 404

        # Anti-enumeration: missing and unverified emails return identical 404.
        r_miss = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth(owner_tok),
            json={"email": f"missing-{uuid.uuid4().hex[:6]}@example.com", "role": "viewer"},
        )
        r_unv = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth(owner_tok),
            json={"email": unverified_email, "role": "viewer"},
        )
        assert r_miss.status_code == 404 and r_unv.status_code == 404
        assert r_miss.json()["detail"] == r_unv.json()["detail"]

        # Owner adds admin, analyst, viewer (normalized email).
        r_adm = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth(owner_tok),
            json={"email": f"  {admin_email.upper()} ", "role": "admin"},
        )
        assert r_adm.status_code == 201, r_adm.text
        admin_mem_id = r_adm.json()["id"]

        r_ana = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth(admin_tok),
            json={"email": analyst_email, "role": "analyst"},
        )
        assert r_ana.status_code == 201, r_ana.text
        analyst_mem_id = r_ana.json()["id"]

        r_vie = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth(admin_tok),
            json={"email": viewer_email, "role": "viewer"},
        )
        assert r_vie.status_code == 201, r_vie.text
        viewer_mem_id = r_vie.json()["id"]

        # Active duplicate -> 409.
        assert (
            client.post(
                f"/api/v1/workspaces/{ws_id}/members",
                headers=_auth(owner_tok),
                json={"email": viewer_email, "role": "viewer"},
            ).status_code
            == 409
        )

        # Admin cannot add another admin -> 403.
        assert (
            client.post(
                f"/api/v1/workspaces/{ws_id}/members",
                headers=_auth(admin_tok),
                json={"email": f"new-{uuid.uuid4().hex[:6]}@example.com", "role": "admin"},
            ).status_code
            == 403
        )

        # WR-B05: Email visibility (owner/admin see emails; analyst/viewer do NOT).
        mem_owner = client.get(f"/api/v1/workspaces/{ws_id}/members", headers=_auth(owner_tok))
        assert mem_owner.status_code == 200
        assert all(item["email"] is not None for item in mem_owner.json()["items"])
        owner_mem_id = next(i["id"] for i in mem_owner.json()["items"] if i["role"] == "owner")

        mem_ana = client.get(f"/api/v1/workspaces/{ws_id}/members", headers=_auth(analyst_tok))
        assert mem_ana.status_code == 200
        assert all(item["email"] is None for item in mem_ana.json()["items"])

        # WR-B05: Unauthorized include_revoked -> 403.
        assert (
            client.get(
                f"/api/v1/workspaces/{ws_id}/members?include_revoked=true",
                headers=_auth(analyst_tok),
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/workspaces/{ws_id}/members?include_revoked=true",
                headers=_auth(viewer_tok),
            ).status_code
            == 403
        )

        # PATCH workspace details: admin allowed, analyst/viewer 403, status field 422.
        assert (
            client.patch(
                f"/api/v1/workspaces/{ws_id}",
                headers=_auth(analyst_tok),
                json={"name": "Nope"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/workspaces/{ws_id}",
                headers=_auth(owner_tok),
                json={"status": "suspended"},
            ).status_code
            == 422
        )
        upd = client.patch(
            f"/api/v1/workspaces/{ws_id}",
            headers=_auth(admin_tok),
            json={"name": "Alpha Updated", "fy_start_month": 1},
        )
        assert upd.status_code == 200 and upd.json()["name"] == "Alpha Updated"

        # WR-B05: Same-role update returns 200 with zero duplicate audit.
        with Session(migrator) as s:
            before_rc = s.execute(
                text(
                    "SELECT count(*) FROM public.audit_events "
                    "WHERE workspace_id = :wid AND event_type = 'workspace.member.role_changed'"
                ),
                {"wid": ws_id},
            ).scalar_one()
        same_role = client.patch(
            f"/api/v1/workspaces/{ws_id}/members/{analyst_mem_id}",
            headers=_auth(admin_tok),
            json={"role": "analyst"},
        )
        assert same_role.status_code == 200
        with Session(migrator) as s:
            after_rc = s.execute(
                text(
                    "SELECT count(*) FROM public.audit_events "
                    "WHERE workspace_id = :wid AND event_type = 'workspace.member.role_changed'"
                ),
                {"wid": ws_id},
            ).scalar_one()
        assert before_rc == after_rc

        # WR-B05: Generic PATCH/DELETE targeting owner returns 403.
        assert (
            client.patch(
                f"/api/v1/workspaces/{ws_id}/members/{owner_mem_id}",
                headers=_auth(owner_tok),
                json={"role": "admin"},
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/api/v1/workspaces/{ws_id}/members/{owner_mem_id}",
                headers=_auth(owner_tok),
            ).status_code
            == 403
        )

        # WR-B05: Repeated authorized revocation returns 200 with zero duplicate audit.
        rev1 = client.delete(
            f"/api/v1/workspaces/{ws_id}/members/{viewer_mem_id}",
            headers=_auth(admin_tok),
        )
        assert rev1.status_code == 200 and rev1.json()["status"] == "revoked"
        with Session(migrator) as s:
            cnt1 = s.execute(
                text(
                    "SELECT count(*) FROM public.audit_events "
                    "WHERE workspace_id = :wid AND event_type = 'workspace.member.revoked' AND target_id = :tid"
                ),
                {"wid": ws_id, "tid": viewer_mem_id},
            ).scalar_one()
        rev2 = client.delete(
            f"/api/v1/workspaces/{ws_id}/members/{viewer_mem_id}",
            headers=_auth(admin_tok),
        )
        assert rev2.status_code == 200 and rev2.json()["status"] == "revoked"
        with Session(migrator) as s:
            cnt2 = s.execute(
                text(
                    "SELECT count(*) FROM public.audit_events "
                    "WHERE workspace_id = :wid AND event_type = 'workspace.member.revoked' AND target_id = :tid"
                ),
                {"wid": ws_id, "tid": viewer_mem_id},
            ).scalar_one()
        assert cnt1 == 1 and cnt2 == 1

        # Revoked viewer immediately loses access (404).
        assert client.get(f"/api/v1/workspaces/{ws_id}", headers=_auth(viewer_tok)).status_code == 404

        # Reactivating revoked viewer succeeds.
        readd = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth(admin_tok),
            json={"email": viewer_email, "role": "viewer"},
        )
        assert readd.status_code == 201 and readd.json()["id"] == viewer_mem_id

        # WR-B05: Self-transfer returns 422.
        self_tx = client.post(
            f"/api/v1/workspaces/{ws_id}/transfer-ownership",
            headers=_auth(owner_tok),
            json={"target_member_id": owner_mem_id},
        )
        assert self_tx.status_code == 422

        # Non-owner transfer -> 403.
        assert (
            client.post(
                f"/api/v1/workspaces/{ws_id}/transfer-ownership",
                headers=_auth(admin_tok),
                json={"target_member_id": analyst_mem_id},
            ).status_code
            == 403
        )

        # Valid ownership transfer: owner -> admin, target -> owner.
        tx = client.post(
            f"/api/v1/workspaces/{ws_id}/transfer-ownership",
            headers=_auth(owner_tok),
            json={"target_member_id": admin_mem_id},
        )
        assert tx.status_code == 200, tx.text
        assert tx.json()["previous_owner_role"] == "admin"
        assert tx.json()["new_owner_member_id"] == admin_mem_id

        # Old owner is now admin (cannot archive -> 403).
        assert (
            client.post(
                f"/api/v1/workspaces/{ws_id}/archive",
                headers=_auth(owner_tok),
                json={"confirm": True},
            ).status_code
            == 403
        )

        # New owner archives workspace with explicit confirm=true (WR-B05).
        arch = client.post(
            f"/api/v1/workspaces/{ws_id}/archive",
            headers=_auth(admin_tok),
            json={"confirm": True},
        )
        assert arch.status_code == 200 and arch.json()["status"] == "archived"

        # Post-archive workspace returns 404 everywhere and is hidden from list.
        assert client.get(f"/api/v1/workspaces/{ws_id}", headers=_auth(admin_tok)).status_code == 404
        assert (
            client.post(
                f"/api/v1/workspaces/{ws_id}/archive",
                headers=_auth(admin_tok),
                json={"confirm": True},
            ).status_code
            == 404
        )
        listed = client.get("/api/v1/workspaces", headers=_auth(admin_tok))
        assert ws_id not in [item["id"] for item in listed.json()["items"]]

        # Clean up test-archived workspace so subsequent migration roundtrip tests run cleanly.
        with Session(migrator) as s:
            s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
            s.commit()


# ---------------------------------------------------------------------------
# WR-B01 (Audit Authenticity) & WR-B02 (Audit Visibility RLS)
# ---------------------------------------------------------------------------


@requires_pg
def test_wrb01_wrb02_audit_authenticity_and_visibility_rls(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    owner_id, _ = _create_verified_user_db(auth_sync_engine, prefix="audown")
    admin_id, admin_email = _create_verified_user_db(auth_sync_engine, prefix="audadm")
    analyst_id, analyst_email = _create_verified_user_db(auth_sync_engine, prefix="audana")
    viewer_id, viewer_email = _create_verified_user_db(auth_sync_engine, prefix="audvie")

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Audit Co', :slug)"),
            {"slug": f"aud-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'admin')"),
            {"wid": ws_id, "email": admin_email},
        )
        s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'analyst')"),
            {"wid": ws_id, "email": analyst_email},
        )
        s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"),
            {"wid": ws_id, "email": viewer_email},
        )
        s.commit()

    # WR-B01: Direct app-role INSERT of fabricated workspace mutation & auth events rejected.
    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
        for forged_event in (
            "workspace.created",
            "workspace.updated",
            "workspace.archived",
            "workspace.member.added",
            "workspace.member.role_changed",
            "workspace.member.revoked",
            "workspace.ownership.transferred",
            "auth.session.created",
        ):
            with pytest.raises(ProgrammingError):
                s.execute(
                    text(
                        """
                        INSERT INTO public.audit_events
                        (workspace_id, actor_user_id, actor_type, event_type, outcome)
                        VALUES (:wid, :uid, 'user', :evt, 'success')
                        """
                    ),
                    {"wid": ws_id, "uid": owner_id, "evt": forged_event},
                )
            s.rollback()
            set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)

    # WR-B02: Only owner and admin can SELECT workspace audit_events; analyst/viewer see 0 rows.
    for uid, expected_gt0 in (
        (owner_id, True),
        (admin_id, True),
        (analyst_id, False),
        (viewer_id, False),
    ):
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=uid, workspace_id=ws_id)
            cnt = s.execute(
                text("SELECT count(*) FROM public.audit_events WHERE workspace_id = :wid"),
                {"wid": ws_id},
            ).scalar_one()
            s.rollback()
        if expected_gt0:
            assert cnt > 0
        else:
            assert cnt == 0


# ---------------------------------------------------------------------------
# WR-B01 / WR-A04: Mandatory Audit-Failure Rollback (SQLSTATE 53300 trigger)
# ---------------------------------------------------------------------------


@requires_pg
def test_mandatory_workspace_audit_failure_rolls_back(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    owner_id, _ = _create_verified_user_db(auth_sync_engine, prefix="rbown")
    _, target_email = _create_verified_user_db(auth_sync_engine, prefix="rbtgt")

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Rollback Co', :slug)"),
            {"slug": f"rb-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        s.commit()

    try:
        with Session(migrator) as s:
            s.execute(
                text(
                    """
                    CREATE OR REPLACE FUNCTION public.fn_test_fail_ws_audit()
                    RETURNS trigger LANGUAGE plpgsql AS $$
                    BEGIN
                        RAISE EXCEPTION USING ERRCODE = '53300', MESSAGE = 'TEST_AUDIT_FAIL';
                    END;
                    $$;
                    DROP TRIGGER IF EXISTS trg_test_fail_ws_audit ON public.audit_events;
                    CREATE TRIGGER trg_test_fail_ws_audit
                    BEFORE INSERT ON public.audit_events
                    FOR EACH ROW EXECUTE FUNCTION public.fn_test_fail_ws_audit();
                    """
                )
            )
            s.commit()

        # Archive & add_member must roll back completely on 53300.
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
            with pytest.raises(DBAPIError):
                s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": ws_id})
            s.rollback()

            set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
            with pytest.raises(DBAPIError):
                s.execute(
                    text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"),
                    {"wid": ws_id, "email": target_email},
                )
            s.rollback()
    finally:
        with Session(migrator) as s:
            s.execute(text("DROP TRIGGER IF EXISTS trg_test_fail_ws_audit ON public.audit_events"))
            s.execute(text("DROP FUNCTION IF EXISTS public.fn_test_fail_ws_audit()"))
            s.commit()

    # Verify workspace stayed active and zero member was added.
    with Session(migrator) as s:
        st = s.execute(
            text("SELECT status FROM public.workspaces WHERE id = :wid"), {"wid": ws_id}
        ).scalar_one()
        mem_cnt = s.execute(
            text("SELECT count(*) FROM public.workspace_memberships WHERE workspace_id = :wid"),
            {"wid": ws_id},
        ).scalar_one()
        assert st == "active"
        assert mem_cnt == 1


# ---------------------------------------------------------------------------
# WR-B03 / WR-B04: Definer Privileges, Concurrency Barrier & Migration Safety
# ---------------------------------------------------------------------------


@requires_pg
def test_wrb04_privileges_and_concurrent_ownership_transfer(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    verify_workspace_database_compatibility(app_engine)

    with Session(migrator) as s:
        bypass = s.execute(
            text("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'agentcloud_security_definer'")
        ).scalar_one()
        assert bypass is False

        for fn_sig in (
            "public.update_workspace_details(uuid,text,text,text,smallint)",
            "public.archive_workspace(uuid)",
            "public.add_workspace_member(uuid,text,text)",
            "public.update_workspace_member_role(uuid,uuid,text)",
            "public.revoke_workspace_member(uuid,uuid)",
            "public.transfer_workspace_ownership(uuid,uuid)",
            "public.list_workspace_members(uuid,boolean,integer,integer)",
            "public.get_workspace_member(uuid,uuid)",
            "public.count_workspace_members(uuid,boolean)",
            "public.is_active_workspace_admin_or_owner(uuid)",
        ):
            pub_exec = s.execute(
                text("SELECT has_function_privilege('public', :sig, 'EXECUTE')"), {"sig": fn_sig}
            ).scalar_one()
            sync_exec = s.execute(
                text("SELECT has_function_privilege('agentcloud_auth_sync', :sig, 'EXECUTE')"),
                {"sig": fn_sig},
            ).scalar_one()
            assert pub_exec is False and sync_exec is False

    # Missing app.current_user_id fails closed (WR-B03).
    with Session(app_engine) as s:
        with pytest.raises(DBAPIError):
            s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": uuid.uuid4()})
        s.rollback()

    # Deterministic 2-thread concurrent ownership transfer (WR-A03 / WR-B04).
    owner_id, _ = _create_verified_user_db(auth_sync_engine, prefix="concown")
    _, m1_email = _create_verified_user_db(auth_sync_engine, prefix="concm1")
    _, m2_email = _create_verified_user_db(auth_sync_engine, prefix="concm2")

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Conc Co', :slug)"),
            {"slug": f"conc-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        m1_id = s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'admin')"),
            {"wid": ws_id, "email": m1_email},
        ).scalar_one()
        m2_id = s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'analyst')"),
            {"wid": ws_id, "email": m2_email},
        ).scalar_one()
        s.commit()

    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def _run_transfer(target_mid: uuid.UUID) -> None:
        eng = create_database_engine(APP_URL, environment="test")
        try:
            with Session(eng) as s:
                set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
                barrier.wait(timeout=10)
                s.execute(
                    text("SELECT public.transfer_workspace_ownership(:wid, :tmid)"),
                    {"wid": ws_id, "tmid": target_mid},
                )
                s.commit()
                with lock:
                    results.append("ok")
        except DBAPIError:
            with lock:
                results.append("err")
        finally:
            eng.dispose()

    t1 = threading.Thread(target=_run_transfer, args=(m1_id,))
    t2 = threading.Thread(target=_run_transfer, args=(m2_id,))
    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)

    assert sorted(results) == ["err", "ok"]
    with Session(migrator) as s:
        owner_cnt = s.execute(
            text(
                "SELECT count(*) FROM public.workspace_memberships "
                "WHERE workspace_id = :wid AND role = 'owner' AND status = 'active'"
            ),
            {"wid": ws_id},
        ).scalar_one()
        assert owner_cnt == 1


@requires_pg
def test_wrb04_migration_downgrade_refuses_archived_then_roundtrips(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    owner_id, _ = _create_verified_user_db(auth_sync_engine, prefix="migown")

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Archive Guard', :slug)"),
            {"slug": f"ag-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": ws_id})
        s.commit()

    cfg = _alembic_config(MIGRATOR_URL)
    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = MIGRATOR_URL
    try:
        try:
            # Downgrade MUST refuse while an archived row exists (WR-B04 / WD-02).
            with pytest.raises(Exception, match="archived workspaces exist"):
                command.downgrade(cfg, "20261214_0006")
        finally:
            # Clean up test fixture archived workspace row so we can verify clean downgrade->upgrade.
            with Session(migrator) as s:
                s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
                s.commit()

        command.downgrade(cfg, "20261214_0006")
        try:
            with Session(app_engine) as s:
                has_ws_upd = s.execute(
                    text(
                        "SELECT pg_catalog.has_column_privilege(current_user, 'public.workspaces', 'name', 'UPDATE')"
                    )
                ).scalar_one()
                assert has_ws_upd is True
        finally:
            command.upgrade(cfg, "head")
    finally:
        if prev_db_url is not None:
            os.environ["DATABASE_URL"] = prev_db_url
        else:
            os.environ.pop("DATABASE_URL", None)

    verify_workspace_database_compatibility(app_engine)
    # Give pool a tiny moment to close cleanly
    time.sleep(0.05)
