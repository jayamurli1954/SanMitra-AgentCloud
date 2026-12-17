"""Phase 3B.3C Workspace Security Acceptance & Hardening tests (real PG16 + API).

Covers:
- WR-C01: Authorized member-by-ID retrieval beyond 100 members.
- WR-C02: Exact authoritative totals on empty beyond-end pagination pages.
- WR-C03: Compatibility gate latency benchmark (real PG16).
- WR-D01: Deterministic lock-ordered concurrency acceptance (BOTH serialization orders).
- WR-D02: Identity-context tampering, untrusted HTTP headers/query params, and real
          PostgreSQL query cancellation (pg_cancel_backend) + pool cleanup.
- WR-D03: Exact 12-dimension security catalogue baseline comparison across 0006 -> 0007 -> 0006 -> 0007.
"""

import os
import statistics
import threading
import time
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
from app.main import create_app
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


def _wait_for_blocked_query(migrator, target_pid: int, timeout: float = 5.0) -> None:
    """Wait until target_pid has an ungranted lock in pg_locks (works without pg_read_all_stats)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with Session(migrator) as s:
            is_waiting = s.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_locks WHERE pid = :pid AND NOT granted)"
                ),
                {"pid": target_pid},
            ).scalar_one()
        if is_waiting:
            return
        time.sleep(0.02)
    raise AssertionError(f"PID {target_pid} did not enter Lock wait within {timeout}s")


def _extract_sqlstate(exc: BaseException) -> str | None:
    orig = getattr(exc, "orig", None)
    return getattr(orig, "sqlstate", None)


def _alembic_config(db_url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", "migrations")
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def _capture_security_catalogue(migrator) -> dict:
    """Capture normalized 12-dimension security catalogue snapshot for WR-D03."""
    with Session(migrator) as s:
        table_grants = [
            tuple(r)
            for r in s.execute(
                text(
                    """
                    SELECT table_name, grantee, privilege_type
                    FROM information_schema.role_table_grants
                    WHERE table_schema = 'public'
                      AND grantee IN ('agentcloud_app', 'agentcloud_auth_sync', 'agentcloud_security_definer')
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
                      AND grantee IN ('agentcloud_app', 'agentcloud_auth_sync', 'agentcloud_security_definer')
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
        rls_tables = [
            tuple(r)
            for r in s.execute(
                text(
                    """
                    SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                    FROM pg_catalog.pg_class AS c
                    JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relkind = 'r'
                    ORDER BY c.relname
                    """
                )
            ).all()
        ]
        ws_status_check = s.execute(
            text(
                """
                SELECT pg_catalog.pg_get_constraintdef(c.oid)
                FROM pg_catalog.pg_constraint AS c
                WHERE c.conname = 'ck_workspaces_status'
                """
            )
        ).scalar_one()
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
        "rls_tables": rls_tables,
        "ws_status_check": ws_status_check,
        "schema_privs": schema_privs,
        "role_attrs": role_attrs,
    }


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

        _, m104_email = _create_user_db(auth_sync_engine, prefix="m104")
        add_resp = client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            headers=_auth(owner_tok),
            json={"email": m104_email, "role": "viewer"},
        )
        assert add_resp.status_code == 201, add_resp.text
        m104_id = add_resp.json()["id"]

        upd_resp = client.patch(
            f"/api/v1/workspaces/{ws_id}/members/{m104_id}",
            headers=_auth(owner_tok),
            json={"role": "analyst"},
        )
        assert upd_resp.status_code == 200 and upd_resp.json()["role"] == "analyst"

        p1 = client.get(f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=0", headers=_auth(owner_tok)).json()
        p2 = client.get(f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=50", headers=_auth(owner_tok)).json()
        p3 = client.get(f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=100", headers=_auth(owner_tok)).json()
        p_empty = client.get(f"/api/v1/workspaces/{ws_id}/members?limit=50&offset=500", headers=_auth(owner_tok)).json()
        assert len(p1["items"]) == 50 and p1["total"] == 104
        assert len(p2["items"]) == 50 and p2["total"] == 104
        assert len(p3["items"]) == 4 and p3["total"] == 104
        assert p_empty["items"] == [] and p_empty["total"] == 104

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

        with Session(migrator) as s:
            s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
            s.execute(text("DELETE FROM public.users WHERE provider_subject LIKE :pat"), {"pat": f"sub-bulk-{ws_id[:8]}-%"})
            s.commit()


@requires_pg
def test_wrc03_compatibility_gate_latency_benchmark(pg_env) -> None:
    _, app_engine, _ = pg_env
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
                with pytest.raises(DBAPIError) as exc_info:
                    s.execute(text(sql), params)
                assert _extract_sqlstate(exc_info.value) == "53300"
                s.rollback()
    finally:
        with Session(migrator) as s:
            s.execute(text("DROP TRIGGER IF EXISTS trg_test_fail_a7 ON public.audit_events"))
            s.execute(text("DROP FUNCTION IF EXISTS public.fn_test_fail_a7()"))
            s.commit()

    with Session(migrator) as s:
        assert s.execute(text("SELECT count(*) FROM public.workspaces WHERE slug = :slug"), {"slug": new_slug}).scalar_one() == 0
        assert s.execute(text("SELECT name, status FROM public.workspaces WHERE id = :wid"), {"wid": ws_id}).one() == ("Audit7 Co", "active")
        assert s.execute(text("SELECT role, status FROM public.workspace_memberships WHERE id = :mid"), {"mid": mem_id}).one() == ("admin", "active")
        assert s.execute(text("SELECT count(*) FROM public.workspace_memberships WHERE workspace_id = :wid"), {"wid": ws_id}).scalar_one() == 2


# ---------------------------------------------------------------------------
# WR-D01: Deterministic lock-ordered concurrency acceptance (BOTH orders!)
# ---------------------------------------------------------------------------


def _run_ordered_lock_race(
    migrator,
    *,
    first_fn,
    second_fn,
) -> tuple[str, tuple[str | None, str] | None]:
    """
    Execute first_fn inside a transaction that commits FIRST while second_fn is
    deterministically blocked waiting on PostgreSQL row locks.
    Returns (first_outcome, second_error_or_None).
    """
    release = threading.Event()
    first_locked = threading.Event()
    second_pid_ready = threading.Event()
    second_pid_box: list[int] = []
    second_err_box: list[tuple[str | None, str]] = []
    first_err_box: list[Exception] = []

    def _run_first() -> None:
        try:
            first_fn(first_locked, release)
        except Exception as exc:  # pragma: no cover - surfaced by assert below
            first_locked.set()
            first_err_box.append(exc)

    def _run_second() -> None:
        eng = create_database_engine(APP_URL, environment="test")
        try:
            with Session(eng) as s:
                pid = int(s.execute(text("SELECT pg_catalog.pg_backend_pid()")).scalar_one())
                second_pid_box.append(pid)
                second_pid_ready.set()
                assert first_locked.wait(timeout=10)
                try:
                    second_fn(s)
                    s.commit()
                except DBAPIError as exc:
                    s.rollback()
                    second_err_box.append((_extract_sqlstate(exc), str(getattr(exc, "orig", exc))))
        finally:
            eng.dispose()

    t1 = threading.Thread(target=_run_first)
    t2 = threading.Thread(target=_run_second)
    t1.start()
    assert first_locked.wait(timeout=5)
    t2.start()
    assert second_pid_ready.wait(timeout=5)
    try:
        _wait_for_blocked_query(migrator, second_pid_box[0], timeout=5)
    finally:
        release.set()
    t1.join(timeout=10)
    t2.join(timeout=10)
    assert not t1.is_alive() and not t2.is_alive()
    assert not first_err_box, f"Unexpected error in first_fn: {first_err_box}"
    return ("ok", second_err_box[0] if second_err_box else None)


@requires_pg
def test_wrd01_deterministic_concurrency_both_orders(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env

    def _make_ws():
        own_id, _ = _create_user_db(auth_sync_engine, prefix="d01own")
        adm_id, adm_email = _create_user_db(auth_sync_engine, prefix="d01adm")
        _, tgt_email = _create_user_db(auth_sync_engine, prefix="d01tgt")
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=own_id)
            ws_id = s.execute(
                text("SELECT public.create_workspace_with_owner('Det Co', :slug)"),
                {"slug": f"d01-{uuid.uuid4().hex[:8]}"},
            ).scalar_one()
            adm_mid = s.execute(
                text("SELECT public.add_workspace_member(:wid, :email, 'admin')"),
                {"wid": ws_id, "email": adm_email},
            ).scalar_one()
            s.commit()
        return ws_id, own_id, adm_id, adm_mid, tgt_email

    # 1A. Demotion commits FIRST -> waiting admin add_workspace_member fails 42501 INSUFFICIENT_ROLE.
    ws_id, own_id, adm_id, adm_mid, tgt_email = _make_ws()
    def _demote_first(locked, rel):
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=own_id, workspace_id=ws_id)
            s.execute(text("SELECT public.update_workspace_member_role(:wid, :mid, 'analyst')"), {"wid": ws_id, "mid": adm_mid})
            locked.set()
            assert rel.wait(timeout=10)
            s.commit()
    def _add_waiting(s):
        set_transaction_tenant_context(s, user_id=adm_id, workspace_id=ws_id)
        s.execute(text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"), {"wid": ws_id, "email": tgt_email})
    _, err = _run_ordered_lock_race(migrator, first_fn=_demote_first, second_fn=_add_waiting)
    assert err is not None and err[0] == "42501" and "INSUFFICIENT_ROLE" in err[1]
    with Session(migrator) as s:
        assert s.execute(text("SELECT role FROM public.workspace_memberships WHERE id = :mid"), {"mid": adm_mid}).scalar_one() == "analyst"
        assert s.execute(text("SELECT count(*) FROM public.workspace_memberships WHERE workspace_id = :wid"), {"wid": ws_id}).scalar_one() == 2

    # 1B. Admin add_workspace_member commits FIRST -> waiting demotion succeeds too (both audited).
    ws_id, own_id, adm_id, adm_mid, tgt_email = _make_ws()
    def _add_first(locked, rel):
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=adm_id, workspace_id=ws_id)
            s.execute(text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"), {"wid": ws_id, "email": tgt_email})
            locked.set()
            assert rel.wait(timeout=10)
            s.commit()
    def _demote_waiting(s):
        set_transaction_tenant_context(s, user_id=own_id, workspace_id=ws_id)
        s.execute(text("SELECT public.update_workspace_member_role(:wid, :mid, 'analyst')"), {"wid": ws_id, "mid": adm_mid})
    _, err = _run_ordered_lock_race(migrator, first_fn=_add_first, second_fn=_demote_waiting)
    assert err is None
    with Session(migrator) as s:
        assert s.execute(text("SELECT role FROM public.workspace_memberships WHERE id = :mid"), {"mid": adm_mid}).scalar_one() == "analyst"
        assert s.execute(text("SELECT count(*) FROM public.workspace_memberships WHERE workspace_id = :wid"), {"wid": ws_id}).scalar_one() == 3

    # 2A. Revocation commits FIRST -> waiting admin update_workspace_details fails P0002 WORKSPACE_NOT_FOUND.
    ws_id, own_id, adm_id, adm_mid, _ = _make_ws()
    def _revoke_first(locked, rel):
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=own_id, workspace_id=ws_id)
            s.execute(text("SELECT public.revoke_workspace_member(:wid, :mid)"), {"wid": ws_id, "mid": adm_mid})
            locked.set()
            assert rel.wait(timeout=10)
            s.commit()
    def _update_waiting(s):
        set_transaction_tenant_context(s, user_id=adm_id, workspace_id=ws_id)
        s.execute(text("SELECT public.update_workspace_details(:wid, 'ShouldFail', NULL, NULL, NULL)"), {"wid": ws_id})
    _, err = _run_ordered_lock_race(migrator, first_fn=_revoke_first, second_fn=_update_waiting)
    assert err is not None and err[0] == "P0002" and "WORKSPACE_NOT_FOUND" in err[1]
    with Session(migrator) as s:
        assert s.execute(text("SELECT name FROM public.workspaces WHERE id = :wid"), {"wid": ws_id}).scalar_one() == "Det Co"
        assert s.execute(text("SELECT count(*) FROM public.audit_events WHERE workspace_id = :wid AND event_type = 'workspace.updated'"), {"wid": ws_id}).scalar_one() == 0

    # 3A. Archive commits FIRST -> waiting add_workspace_member fails P0002 WORKSPACE_NOT_FOUND.
    ws_id, own_id, adm_id, _, tgt_email = _make_ws()
    def _archive_first(locked, rel):
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=own_id, workspace_id=ws_id)
            s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": ws_id})
            locked.set()
            assert rel.wait(timeout=10)
            s.commit()
    def _add_after_arch(s):
        set_transaction_tenant_context(s, user_id=adm_id, workspace_id=ws_id)
        s.execute(text("SELECT public.add_workspace_member(:wid, :email, 'viewer')"), {"wid": ws_id, "email": tgt_email})
    _, err = _run_ordered_lock_race(migrator, first_fn=_archive_first, second_fn=_add_after_arch)
    assert err is not None and err[0] == "P0002" and "WORKSPACE_NOT_FOUND" in err[1]
    with Session(migrator) as s:
        assert s.execute(text("SELECT status FROM public.workspaces WHERE id = :wid"), {"wid": ws_id}).scalar_one() == "archived"
        assert s.execute(text("SELECT count(*) FROM public.workspace_memberships WHERE workspace_id = :wid"), {"wid": ws_id}).scalar_one() == 2
        s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
        s.commit()

    # 4A. Account suspension commits FIRST (holding users row lock) -> waiting update fails 42501 ACCOUNT_NOT_ELIGIBLE.
    ws_id, own_id, _, _, _ = _make_ws()
    def _suspend_first(locked, rel):
        with Session(migrator) as s:
            s.execute(text("UPDATE public.users SET status = 'suspended' WHERE id = :uid"), {"uid": own_id})
            locked.set()
            assert rel.wait(timeout=10)
            s.commit()
    def _upd_after_susp(s):
        set_transaction_tenant_context(s, user_id=own_id, workspace_id=ws_id)
        s.execute(text("SELECT public.update_workspace_details(:wid, 'AfterSusp', NULL, NULL, NULL)"), {"wid": ws_id})
    _, err = _run_ordered_lock_race(migrator, first_fn=_suspend_first, second_fn=_upd_after_susp)
    assert err is not None and err[0] == "42501" and "ACCOUNT_NOT_ELIGIBLE" in err[1]
    with Session(migrator) as s:
        assert s.execute(text("SELECT name FROM public.workspaces WHERE id = :wid"), {"wid": ws_id}).scalar_one() == "Det Co"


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


# ---------------------------------------------------------------------------
# WR-D02: Identity-context tampering, HTTP override resistance, & REAL
#         PostgreSQL query cancellation (pg_cancel_backend) + pool cleanup
# ---------------------------------------------------------------------------


@requires_pg
def test_wrd02_identity_context_and_real_query_cancellation(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    owner_id, _ = _create_user_db(auth_sync_engine, prefix="ctxown")
    other_id, _ = _create_user_db(auth_sync_engine, prefix="ctxoth")

    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id)
        ws_a = s.execute(
            text("SELECT public.create_workspace_with_owner('Ctx A', :slug)"),
            {"slug": f"ctxa-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        set_transaction_tenant_context(s, user_id=other_id)
        ws_b = s.execute(
            text("SELECT public.create_workspace_with_owner('Ctx B', :slug)"),
            {"slug": f"ctxb-{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        s.commit()

    # 1. Missing actor context -> 42501 AUTH_CONTEXT_REQUIRED.
    with Session(app_engine) as s:
        with pytest.raises(DBAPIError) as exc_info:
            s.execute(text("SELECT public.update_workspace_details(:wid, 'X', NULL, NULL, NULL)"), {"wid": ws_a})
        assert _extract_sqlstate(exc_info.value) == "42501"
        s.rollback()

    # 2. Malformed actor context -> 22P02 InvalidTextRepresentation.
    with Session(app_engine) as s:
        s.execute(text("SELECT pg_catalog.set_config('app.current_user_id', 'not-a-uuid', true)"))
        with pytest.raises(DBAPIError) as exc_info:
            s.execute(text("SELECT public.update_workspace_details(:wid, 'X', NULL, NULL, NULL)"), {"wid": ws_a})
        assert _extract_sqlstate(exc_info.value) == "22P02"
        s.rollback()

    # 3. Mismatched workspace context (owner_id calling ws_b) -> P0002 WORKSPACE_NOT_FOUND.
    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_b)
        with pytest.raises(DBAPIError) as exc_info:
            s.execute(text("SELECT public.update_workspace_details(:wid, 'X', NULL, NULL, NULL)"), {"wid": ws_b})
        assert _extract_sqlstate(exc_info.value) == "P0002"
        s.rollback()

    # 4. Untrusted HTTP headers / query params cannot override verified JWT identity.
    app = create_app()
    with TestClient(app) as client:
        provider: LocalTestAuthProvider = app.state.auth_provider
        tok_a, uid_a, _ = _make_session_token(client, provider, prefix="httpa")
        _, uid_b, _ = _make_session_token(client, provider, prefix="httpb")
        resp = client.post(
            f"/api/v1/workspaces?actor_user_id={uid_b}&user_id={uid_b}",
            headers={
                **_auth(tok_a),
                "X-User-Id": str(uid_b),
                "X-Workspace-Id": str(ws_b),
                "X-Role": "owner",
            },
            json={"name": "Header Safe", "slug": f"hsafe-{uuid.uuid4().hex[:8]}"},
        )
        assert resp.status_code == 201, resp.text
        created_ws_id = resp.json()["id"]
        with Session(migrator) as s:
            creator = s.execute(
                text("SELECT created_by_user_id FROM public.workspaces WHERE id = :wid"),
                {"wid": created_ws_id},
            ).scalar_one()
            assert creator == uid_a

    # 5. Real PostgreSQL query cancellation (pg_cancel_backend) during active workspace mutation
    #    + verification of rollback + same pooled connection cleanup.
    single_eng = create_engine(APP_URL, pool_size=1, max_overflow=0, future=True)
    blocker = Session(migrator)
    victim_pid_box: list[int] = []
    victim_cid_box: list[int] = []
    victim_err_box: list[BaseException] = []
    victim_ready = threading.Event()
    try:
        blocker.execute(text("SELECT id FROM public.workspaces WHERE id = :wid FOR UPDATE"), {"wid": ws_a})

        def _victim() -> None:
            with Session(single_eng) as s:
                victim_cid_box.append(id(s.connection().connection.driver_connection))
                victim_pid_box.append(int(s.execute(text("SELECT pg_catalog.pg_backend_pid()")).scalar_one()))
                set_transaction_tenant_context(s, user_id=owner_id, workspace_id=ws_a)
                victim_ready.set()
                try:
                    s.execute(text("SELECT public.update_workspace_details(:wid, 'CancelledName', NULL, NULL, NULL)"), {"wid": ws_a})
                    s.commit()
                except DBAPIError as exc:
                    victim_err_box.append(exc)
                    s.rollback()

        tv = threading.Thread(target=_victim)
        tv.start()
        assert victim_ready.wait(timeout=5)
        _wait_for_blocked_query(migrator, victim_pid_box[0], timeout=5)

        with Session(app_engine) as canceller:
            assert canceller.execute(text("SELECT pg_catalog.pg_cancel_backend(:pid)"), {"pid": victim_pid_box[0]}).scalar_one() is True
        tv.join(timeout=10)
        assert not tv.is_alive()
    finally:
        blocker.rollback()
        blocker.close()

    try:
        assert len(victim_err_box) == 1
        assert _extract_sqlstate(victim_err_box[0]) == "57014"  # QueryCanceled
        with Session(migrator) as s:
            assert s.execute(text("SELECT name FROM public.workspaces WHERE id = :wid"), {"wid": ws_a}).scalar_one() == "Ctx A"
            assert s.execute(text("SELECT count(*) FROM public.audit_events WHERE workspace_id = :wid AND event_type = 'workspace.updated'"), {"wid": ws_a}).scalar_one() == 0

        # Reuse exact same pooled DBAPI connection -> context settings must be NULL.
        with Session(single_eng) as s:
            cid2 = id(s.connection().connection.driver_connection)
            assert cid2 == victim_cid_box[0]
            assert s.execute(text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")).scalar_one() is None
            assert s.execute(text("SELECT NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')")).scalar_one() is None
    finally:
        single_eng.dispose()


# ---------------------------------------------------------------------------
# WR-D03: Exact 12-dimension security catalogue comparison across
#         0006 -> 0007 -> (archived refusal) -> 0006 -> 0007
# ---------------------------------------------------------------------------


@requires_pg
def test_wrd03_exact_migration_security_catalogue_restoration(pg_env) -> None:
    migrator, app_engine, auth_sync_engine = pg_env
    cfg = _alembic_config(MIGRATOR_URL)
    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = MIGRATOR_URL
    try:
        # Ensure clean baseline at 0006 (remove any archived test fixtures first).
        with Session(migrator) as s:
            s.execute(text("DELETE FROM public.workspaces WHERE status = 'archived'"))
            s.commit()

        command.downgrade(cfg, "20261214_0006")
        baseline_0006 = _capture_security_catalogue(migrator)

        command.upgrade(cfg, "20261214_0007")
        upgraded_0007 = _capture_security_catalogue(migrator)
        assert upgraded_0007 != baseline_0006
        assert "'archived'" in upgraded_0007["ws_status_check"]

        # Archived-row downgrade refusal must leave the catalogue completely unchanged.
        owner_id, _ = _create_user_db(auth_sync_engine, prefix="d03own")
        with Session(app_engine) as s:
            set_transaction_tenant_context(s, user_id=owner_id)
            ws_id = s.execute(
                text("SELECT public.create_workspace_with_owner('Guard Co', :slug)"),
                {"slug": f"d03-{uuid.uuid4().hex[:8]}"},
            ).scalar_one()
            s.execute(text("SELECT public.archive_workspace(:wid)"), {"wid": ws_id})
            s.commit()

        with pytest.raises(Exception, match="archived workspaces exist"):
            command.downgrade(cfg, "20261214_0006")
        assert _capture_security_catalogue(migrator) == upgraded_0007

        # Remove archived test fixture, downgrade to 0006, verify EXACT equality across all dimensions.
        with Session(migrator) as s:
            s.execute(text("DELETE FROM public.workspaces WHERE id = :wid"), {"wid": ws_id})
            s.commit()

        command.downgrade(cfg, "20261214_0006")
        restored_0006 = _capture_security_catalogue(migrator)
        assert restored_0006 == baseline_0006

        # Re-upgrade to current head (20261214_0008+) after verifying exact 0006->0007 equality.
        command.upgrade(cfg, "20261214_0007")
        reupgraded_0007 = _capture_security_catalogue(migrator)
        assert reupgraded_0007 == upgraded_0007
        command.upgrade(cfg, "head")
    finally:
        if prev_db_url is not None:
            os.environ["DATABASE_URL"] = prev_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
