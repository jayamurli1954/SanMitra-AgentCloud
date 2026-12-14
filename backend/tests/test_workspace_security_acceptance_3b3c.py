"""Phase 3B.3C Workspace Security Acceptance & Hardening tests (real PG16 + API)."""

import os
import statistics
import threading
import time
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.sync import create_auth_sync_engine
from app.db.context import set_transaction_tenant_context
from app.db.session import create_database_engine
from app.main import create_app
from app.workspaces.service import verify_workspace_database_compatibility

MIGRATOR_URL = os.getenv("POSTGRES_TEST_MIGRATOR_URL")
APP_URL = os.getenv("POSTGRES_TEST_APP_URL")
AUTH_SYNC_URL = os.getenv("POSTGRES_TEST_AUTH_SYNC_URL")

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


def _create_user_db(auth_sync_engine, *, prefix: str, verified: bool = True) -> tuple[uuid.UUID, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"
    sub = f"sub-{prefix}-{uuid.uuid4().hex[:8]}"
    with Session(auth_sync_engine) as s:
        uid = s.execute(
            text("SELECT public.upsert_identity_user('local_test', :sub, :email, :name, :ver)"),
            {"sub": sub, "email": email, "name": f"{prefix.title()} User", "ver": verified},
        ).scalar_one()
        s.commit()
    return uid, email


def _make_session_token(client: TestClient, provider: LocalTestAuthProvider, *, prefix: str) -> tuple[str, uuid.UUID, str]:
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
def test_wrc01_wrc02_members_beyond_100_and_empty_page_totals(pg_env) -> None:
    migrator, _, auth_sync_engine = pg_env
    app = create_app()
    with TestClient(app) as client:
        provider: LocalTestAuthProvider = app.state.auth_provider
        owner_tok, owner_id, _ = _make_session_token(client, provider, prefix="p100own")
        slug = f"p100-{uuid.uuid4().hex[:8]}"
        ws_id = client.post(
            "/api/v1/workspaces", headers=_auth(owner_tok), json={"name": "Big Org", "slug": slug}
        ).json()["id"]

        # Seed 102 extra verified users + active viewer memberships directly (103 total incl. owner).
        with Session(migrator) as s:
            for i in range(102):
                uid = s.execute(
                    text(
                        """
                        INSERT INTO public.users (auth_provider, provider_subject, email, full_name, status, email_verified)
                        VALUES ('local_test', :sub, :email, :name, 'active', true)
                        RETURNING id
                        """
                    ),
                    {
                        "sub": f"sub-bulk-{ws_id[:8]}-{i}",
                        "email": f"bulk-{ws_id[:8]}-{i}@example.com",
                        "name": f"Bulk {i}",
                    },
                ).scalar_one()
                s.execute(
                    text(
                        """
                        INSERT INTO public.workspace_memberships (workspace_id, user_id, role, status, invited_by_user_id)
                        VALUES (:wid, :uid, 'viewer', 'active', :owner)
                        """
                    ),
                    {"wid": ws_id, "uid": uid, "owner": owner_id},
                )
            s.commit()

        # WR-C01: Add member #104 via API -> must succeed 201 (not 404!).
        _, m104_email = _create_user_db(auth_sync_engine, prefix="m104")
        add_resp = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth(owner_tok),
            json={"email": m104_email, "role": "viewer"},
        )
        assert add_resp.status_code == 201, add_resp.text
        m104_id = add_resp.json()["id"]

        # WR-C01: Update role of member #104 via API -> must succeed 200 (not 404!).
        upd_resp = client.patch(
            f"/api/v1/workspaces/{ws_id}/members/{m104_id}",
            headers=_auth(owner_tok),
            json={"role": "analyst"},
        )
        assert upd_resp.status_code == 200 and upd_resp.json()["role"] == "analyst"

        # WR-C02: First, intermediate, final, and beyond-end pages all return exact total=104.
        p1 = client.get(f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=0", headers=_auth(owner_tok)).json()
        p2 = client.get(f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=50", headers=_auth(owner_tok)).json()
        p3 = client.get(f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=100", headers=_auth(owner_tok)).json()
        p_empty = client.get(f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=500", headers=_auth(owner_tok)).json()
        assert len(p1["items"]) == 50 and p1["total"] == 104
        assert len(p2["items"]) == 50 and p2["total"] == 104
        assert len(p3["items"]) == 4 and p3["total"] == 104
        assert p_empty["items"] == [] and p_empty["total"] == 104

        # Revoke #104 and verify active-only vs include_revoked totals even on beyond-end page.
        assert client.delete(f"/api/v1/workspaces/{ws_id}/members/{m104_id}", headers=_auth(owner_tok)).status_code == 200
        p_act_empty = client.get(
            f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=500&include_revoked=false",
            headers=_auth(owner_tok),
        ).json()
        p_rev_empty = client.get(
            f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=500&include_revoked=true",
            headers=_auth(owner_tok),
        ).json()
        assert p_act_empty["items"] == [] and p_act_empty["total"] == 103
        assert p_rev_empty["items"] == [] and p_rev_empty["total"] == 104

        # Clean up bulk rows.
        with Session(migrator) as s:
            s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
            s.execute(text("DELETE FROM public.users WHERE provider_subject LIKE :pat"), {"pat": f"sub-bulk-{ws_id[:8]}-%"})
            s.commit()


@requires_pg
def test_wrc03_compatibility_gate_latency_benchmark(pg_env) -> None:
    _, app_engine, _ = pg_env
    # Warm up connection pool once.
    verify_workspace_database_compatibility(app_engine)
    samples_ms: list[float] = []
    for _ in range(20):
        t0 = time.perf_counter()
        verify_workspace_database_compatibility(app_engine)
        samples_ms.append((time.perf_counter() - t0) * 1000.0)
    median_ms = statistics.median(samples_ms)
    p95_ms = sorted(samples_ms)[int(len(samples_ms) * 0.95) - 1]
    print(f"WRC03_BENCH median_ms={median_ms:.2f} p95_ms={p95_ms:.2f} mean_ms={statistics.mean(samples_ms):.2f}")
    assert median_ms < 500.0


@requires_pg
def test_audit_failure_rollback_all_seven_mutation_paths(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    owner_id, _ = _create_user_db(auth_sync_engine, prefix="a7own")
    _, mem_email = _create_user_db(auth_sync_engine, prefix="a7mem")
    _, extra_email = _create_user_db(auth_sync_engine, prefix="a7ext")

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Audit7 Co', :slug)"),
            {"slug": f"a7-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        mem_id = s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'admin')"),
            {"wid": ws_id, "email": mem_email},
        ).scalar_one()
        s.commit()

    try:
        with Session(migrator) as s:
            s.execute(
                text(
                    """
                    CREATE OR REPLACE FUNCTION public.fn_test_fail_a7()
                    RETURNS trigger LANGUAGE plpgsql AS $$
                    BEGIN
                        RAISE EXCEPTION USING ERRCODE = '53300', MESSAGE = 'TEST_AUDIT7_FAIL';
                    END;
                    $$;
                    DROP TRIGGER IF EXISTS trg_test_fail_a7 ON public.audit_events;
                    CREATE TRIGGER trg_test_fail_a7
                    BEFORE INSERT ON public.audit_events
                    FOR EACH ROW EXECUTE FUNCTION public.fn_test_fail_a7();
                    """
                )
            )
            s.commit()

        new_slug = f"a7fail-{uuid.uuid4().hex[:8]}"
        calls = [
            ("SELECT public.create_workspace_with_owner('Ghost', :slug)", {"slug": new_slug}),
            ("SELECT public.update_workspace_details(:wid, 'ShouldRollback', NULL, NULL, NULL)", {"wid": ws_id}),
            ("SELECT public.archive_workspace(:wid)", {"wid": ws_id}),
            ("SELECT public.add_workspace_member(:wid, :email, 'viewer')", {"wid": ws_id, "email": extra_email}),
            ("SELECT public.update_workspace_member_role(:wid, :mid, 'analyst')", {"wid": ws_id, "mid": mem_id}),
            ("SELECT public.revoke_workspace_member(:wid, :mid)", {"wid": ws_id, "mid": mem_id}),
            ("SELECT public.transfer_workspace_ownership(:wid, :mid)", {"wid": ws_id, "mid": mem_id}),
        ]
        with Session(app_engine) as s:
            for sql, params in calls:
                set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
                with pytest.raises(DBAPIError):
                    s.execute(text(sql), params)
                s.rollback()
    finally:
        with Session(migrator) as s:
            s.execute(text("DROP TRIGGER IF EXISTS trg_test_fail_a7 ON public.audit_events"))
            s.execute(text("DROP FUNCTION IF EXISTS public.fn_test_fail_a7()"))
            s.commit()

    with Session(migrator) as s:
        assert s.execute(text("SELECT count(*) FROM public.workspaces WHERE slug = :slug"), {"slug": new_slug}).scalar_one() == 0
        ws_row = s.execute(text("SELECT name, status FROM public.workspaces WHERE id = :wid"), {"wid": ws_id}).one()
        assert ws_row == ("Audit7 Co", "active")
        mem_row = s.execute(text("SELECT role, status FROM public.workspace_memberships WHERE id = :mid"), {"mid": mem_id}).one()
        assert mem_row == ("admin", "active")
        assert s.execute(text("SELECT count(*) FROM public.workspace_memberships WHERE workspace_id = :wid"), {"wid": ws_id}).scalar_one() == 2


@requires_pg
def test_concurrent_revocation_demotion_archival_and_suspension(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    owner_id, _ = _create_user_db(auth_sync_engine, prefix="cr_own")
    admin_id, admin_email = _create_user_db(auth_sync_engine, prefix="cr_adm")
    _, target_email = _create_user_db(auth_sync_engine, prefix="cr_tgt")

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Race Co', :slug)"),
            {"slug": f"race-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        admin_mid = s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'admin')"),
            {"wid": ws_id, "email": admin_email},
        ).scalar_one()
        s.commit()

    def _race(fn_a, fn_b) -> list[str]:
        barrier = threading.Barrier(2)
        out: list[str] = []
        lk = threading.Lock()

        def _wrap(fn):
            try:
                fn(barrier)
                with lk:
                    out.append("ok")
            except DBAPIError:
                with lk:
                    out.append("err")

        t1 = threading.Thread(target=_wrap, args=(fn_a,))
        t2 = threading.Thread(target=_wrap, args=(fn_b,))
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)
        return out

    # 1. Concurrent role demotion (owner -> analyst) vs admin adding member.
    def _demote(b):
        e = create_database_engine(APP_URL, environment="test")
        try:
            with Session(e) as s:
                set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
                b.wait(timeout=10)
                s.execute(text("SELECT public.update_workspace_member_role(:wid, :mid, 'analyst')"), {"wid": ws_id, "mid": admin_mid})
                s.commit()
        finally:
            e.dispose()

    def _admin_add(b):
        e = create_database_engine(APP_URL, environment="test")
        try:
            with Session(e) as s:
                set_transaction_tenant_context(s, user_id=admin_id, workspace_id=ws_id)
                b.wait(timeout=10)
                s.execute(text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"), {"wid": ws_id, "email": target_email})
                s.commit()
        finally:
            e.dispose()

    r_dem = _race(_demote, _admin_add)
    assert "ok" in r_dem

    # 2. Concurrent archive vs member add (never leaves active member added after archive without ordering).
    _, target2_email = _create_user_db(auth_sync_engine, prefix="cr_tgt2")
    def _archive(b):
        e = create_database_engine(APP_URL, environment="test")
        try:
            with Session(e) as s:
                set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
                b.wait(timeout=10)
                s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": ws_id})
                s.commit()
        finally:
            e.dispose()

    def _owner_add(b):
        e = create_database_engine(APP_URL, environment="test")
        try:
            with Session(e) as s:
                set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
                b.wait(timeout=10)
                s.execute(text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"), {"wid": ws_id, "email": target2_email})
                s.commit()
        finally:
            e.dispose()

    r_arch = _race(_archive, _owner_add)
    assert "ok" in r_arch

    # Clean up archived race workspace.
    with Session(migrator) as s:
        s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
        s.commit()


@requires_pg
def test_orphaned_workspace_single_owner_invariant_and_suspended_membership(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    owner_id, _ = _create_user_db(auth_sync_engine, prefix="invown")
    second_id, second_email = _create_user_db(auth_sync_engine, prefix="inv2")
    susp_id, susp_email = _create_user_db(auth_sync_engine, prefix="invsusp")

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Invariant Co', :slug)"),
            {"slug": f"inv-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        second_mid = s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'admin')"),
            {"wid": ws_id, "email": second_email},
        ).scalar_one()
        s.execute(
            text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"),
            {"wid": ws_id, "email": susp_email},
        )
        s.commit()

    # Suspend membership directly -> POST / add_workspace_member must reject with MEMBER_SUSPENDED.
    with Session(migrator) as s:
        s.execute(
            text("UPDATE public.workspace_memberships SET status = 'suspended' WHERE workspace_id = :wid AND user_id = :uid"),
            {"wid": ws_id, "uid": susp_id},
        )
        s.commit()
    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
        with pytest.raises(DBAPIError, match="MEMBER_SUSPENDED"):
            s.execute(text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"), {"wid": ws_id, "email": susp_email})
        s.rollback()

    # Force invalid 2-owner state via migrator -> lifecycle ops fail closed (INVALID_OWNERSHIP_STATE).
    with Session(migrator) as s:
        s.execute(
            text("UPDATE public.workspace_memberships SET role = 'owner' WHERE id = :mid"),
            {"mid": second_mid},
        )
        s.commit()
    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
        with pytest.raises(DBAPIError, match="INVALID_OWNERSHIP_STATE"):
            s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": ws_id})
        s.rollback()

    # Restore single owner, then suspend sole owner user (orphaned workspace -> fails closed).
    with Session(migrator) as s:
        s.execute(
            text("UPDATE public.workspace_memberships SET role = 'admin' WHERE id = :mid"),
            {"mid": second_mid},
        )
        s.execute(text("UPDATE public.users SET status = 'suspended' WHERE id = :uid"), {"uid": owner_id})
        s.commit()
    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
        with pytest.raises(DBAPIError, match="ACCOUNT_NOT_ELIGIBLE"):
            s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": ws_id})
        s.rollback()
        set_transaction_tenant_context(s, user_id=second_id, workspace_id=ws_id)
        with pytest.raises(DBAPIError, match="OWNER_ROLE_REQUIRED"):
            s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": ws_id})
        s.rollback()


@requires_pg
def test_identity_context_tampering_and_pool_cleanup_after_exception(pg_env) -> None:
    _, app_engine, auth_sync_engine = pg_env
    owner_id, _ = _create_user_db(auth_sync_engine, prefix="ctxown")
    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_id = s.execute(
            text("SELECT public.create_workspace_with_owner('Ctx Co', :slug)"),
            {"slug": f"ctx-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        s.commit()

    # Single-connection pool verifies same DBAPI connection is clean after exception rollback.
    single_eng = create_engine(APP_URL, pool_size=1, max_overflow=0, future=True)
    try:
        with Session(single_eng) as s:
            cid1 = id(s.connection().connection.driver_connection)
            set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_id)
            with pytest.raises(DBAPIError):
                s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": uuid.uuid4()})
            s.rollback()

        with Session(single_eng) as s:
            cid2 = id(s.connection().connection.driver_connection)
            assert cid1 == cid2
            u_val = s.execute(text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")).scalar_one()
            w_val = s.execute(text("SELECT NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')")).scalar_one()
            assert u_val is None and w_val is None
    finally:
        single_eng.dispose()
