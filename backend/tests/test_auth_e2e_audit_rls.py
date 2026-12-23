import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import os
import threading
import time
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DataError, ProgrammingError
from sqlalchemy.orm import Session

from app.auth.audit import (
    AuthAuditPersistenceError,
    record_auth_audit_event_sync,
    sanitize_auth_metadata,
)
from app.auth.dependencies import get_auth_provider
from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.provider import AuthConfigurationError, AuthProviderUnavailableError
from app.auth.request_context import (
    get_app_engine,
    get_auth_sync_engine,
    verify_auth_database_compatibility,
)
from app.auth.sessions import (
    SessionConflictError,
    SessionExpiredError,
    SessionRevokedError,
    logout_all_sessions_from_access_token,
    logout_session_from_access_token,
    register_session_from_access_token,
)
from app.db.context import set_transaction_tenant_context
from app.main import create_app

MIGRATOR_URL = os.getenv("POSTGRES_TEST_MIGRATOR_URL")
APP_URL = os.getenv("POSTGRES_TEST_APP_URL")
AUTH_SYNC_URL = os.getenv("POSTGRES_TEST_AUTH_SYNC_URL")

# CI-03: Fail if running in CI with missing database configuration
if os.getenv("CI") == "true" and not (MIGRATOR_URL and APP_URL and AUTH_SYNC_URL):
    raise RuntimeError(
        "CI=true requires POSTGRES_TEST_MIGRATOR_URL, POSTGRES_TEST_APP_URL, and "
        "POSTGRES_TEST_AUTH_SYNC_URL; PostgreSQL tests must not be skipped in CI."
    )

for _label, _url in (
    ("POSTGRES_TEST_MIGRATOR_URL", MIGRATOR_URL),
    ("POSTGRES_TEST_APP_URL", APP_URL),
    ("POSTGRES_TEST_AUTH_SYNC_URL", AUTH_SYNC_URL),
):
    if _url:
        _db_name = make_url(_url).database
        if _db_name != "agentcloud_test":
            raise RuntimeError(f"{_label} must target 'agentcloud_test', got {_db_name!r}")

_PG_SKIP = pytest.mark.skipif(
    not MIGRATOR_URL or not APP_URL or not AUTH_SYNC_URL,
    reason="POSTGRES_TEST_MIGRATOR_URL, POSTGRES_TEST_APP_URL, and POSTGRES_TEST_AUTH_SYNC_URL are not configured",
)


@pytest.fixture(scope="module")
def pg_engines():
    migrator = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    # pool_size=1 guarantees physical connection reuse across sequential requests.
    app_engine = create_engine(APP_URL, pool_size=1, max_overflow=0, pool_pre_ping=True)
    auth_sync_engine = create_engine(AUTH_SYNC_URL, pool_pre_ping=True)
    try:
        yield migrator, app_engine, auth_sync_engine
    finally:
        auth_sync_engine.dispose()
        app_engine.dispose()
        migrator.dispose()


def _create_user(auth_sync_engine, *, email: str | None = None, email_verified: bool = True):
    sub = str(uuid.uuid4())
    em = email or f"e2e-{uuid.uuid4().hex[:10]}@example.test"
    with Session(auth_sync_engine) as s:
        uid = s.execute(
            text("SELECT public.upsert_identity_user('local_test', :s, :e, 'E2E User', :v)").bindparams(
                s=sub, e=em, v=email_verified
            )
        ).scalar_one()
        s.commit()
    return uid, sub, em


def _mint(
    provider: LocalTestAuthProvider,
    *,
    subject: str,
    email: str,
    session_id: str | None = None,
    session_created_at: datetime | None = None,
    email_confirmed: bool = True,
) -> tuple[str, str]:
    sid = session_id or str(uuid.uuid4())
    now = datetime.now(UTC).replace(microsecond=0)
    created = (session_created_at or now).astimezone(UTC)
    tok = provider.mint_test_token(
        subject=subject,
        session_id=sid,
        email=email,
        email_confirmed=email_confirmed,
        issued_at=now,
        extra_claims={"session_created_at": int(created.timestamp())},
    )
    return tok, sid


# ---------------------------------------------------------------------------
# E-01 / E-04: Persistent authentication audit event controls
# ---------------------------------------------------------------------------


def test_sanitize_auth_metadata_rejects_disallowed_keys_and_oversize() -> None:
    assert sanitize_auth_metadata({"provider": "local_test", "revoked_count": 2}) == {
        "provider": "local_test",
        "revoked_count": 2,
    }
    with pytest.raises(ValueError, match="Disallowed"):
        sanitize_auth_metadata({"password": "secret"})
    with pytest.raises(ValueError, match="Disallowed"):
        sanitize_auth_metadata({"raw_token": "eyJ..."})
    with pytest.raises(ValueError, match="controlled identifier"):
        sanitize_auth_metadata({"reason_code": "x" * 1200})
    # EI-R01: Free-text, nested objects/arrays, invalid enumerations rejected.
    with pytest.raises(ValueError, match="controlled identifier"):
        sanitize_auth_metadata({"reason_code": "arbitrary sensitive free text"})
    with pytest.raises(ValueError, match="Nested"):
        sanitize_auth_metadata({"reason_code": {"nested": "bad"}})
    with pytest.raises(ValueError, match="Nested"):
        sanitize_auth_metadata({"provider": ["local_test"]})
    with pytest.raises(ValueError, match="provider"):
        sanitize_auth_metadata({"provider": "unknown_idp"})
    with pytest.raises(ValueError, match="http_status"):
        sanitize_auth_metadata({"http_status": 999})
    with pytest.raises(ValueError, match="boolean"):
        sanitize_auth_metadata({"provider_revoked": "true"})


@_PG_SKIP
def test_auth_audit_allowlist_privileges_and_append_only_e01(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    uid, _, _ = _create_user(auth_sync_engine)

    # 1. Valid authenticated and system events persist with workspace_id=NULL.
    with pytest.raises(ValueError, match="target_id"):
        record_auth_audit_event_sync(
            app_engine,
            event_type="auth.session.created",
            outcome="success",
            actor_type="user",
            actor_user_id=uid,
            target_type="auth_session",
            metadata={"provider": "local_test"},
        )
    a1 = record_auth_audit_event_sync(
        app_engine,
        event_type="auth.session.created",
        outcome="success",
        actor_type="user",
        actor_user_id=uid,
        target_type="auth_session",
        target_id=uuid.uuid4(),
        metadata={"provider": "local_test", "session_outcome": "active"},
    )
    a2 = record_auth_audit_event_sync(
        app_engine,
        event_type="auth.session.denied",
        outcome="denied",
        actor_type="system",
        target_type="auth_session",
        metadata={"reason_code": "InvalidTokenError", "http_status": 401},
    )
    assert a1 is not None and a2 is not None

    with Session(migrator) as s:
        row1 = s.execute(
            text("SELECT workspace_id, actor_user_id, actor_type, event_type, outcome FROM public.audit_events WHERE id = :id").bindparams(id=a1)
        ).one()
        assert row1 == (None, uid, "user", "auth.session.created", "success")

    # 2. Arbitrary auth.* event, invalid actor/user combo, disallowed metadata key & oversized rejected.
    with Session(app_engine) as s:
        for stmt in (
            "SELECT public.record_auth_audit_event(NULL, 'system', 'auth.arbitrary.event', NULL, NULL, 'denied', '{}'::jsonb)",
            "SELECT public.record_auth_audit_event(NULL, 'user', 'auth.session.created', NULL, NULL, 'success', '{}'::jsonb)",
            "SELECT public.record_auth_audit_event(gen_random_uuid(), 'system', 'auth.session.denied', NULL, NULL, 'denied', '{}'::jsonb)",
            "SELECT public.record_auth_audit_event(NULL, 'system', 'auth.session.denied', NULL, NULL, 'denied', '{\"jwt\":\"raw\"}'::jsonb)",
            "SELECT public.record_auth_audit_event(NULL, 'system', 'auth.session.denied', NULL, NULL, 'denied', jsonb_build_object('reason_code', repeat('a', 1200)))",
        ):
            with pytest.raises(DataError) as exc_info:
                s.execute(text(stmt))
            assert (getattr(exc_info.value.orig, "sqlstate", None) or getattr(exc_info.value.orig, "pgcode", None)) == "22023"
            s.rollback()

    # 3. PUBLIC & agentcloud_auth_sync cannot execute record_auth_audit_event.
    with Session(migrator) as s:
        pub_exec = s.execute(
            text(
                "SELECT pg_catalog.has_function_privilege('public', "
                "'public.record_auth_audit_event(uuid,text,text,text,uuid,text,jsonb)', 'EXECUTE')"
            )
        ).scalar_one()
        assert pub_exec is False
    with Session(auth_sync_engine) as s:
        with pytest.raises(ProgrammingError):
            s.execute(
                text(
                    "SELECT public.record_auth_audit_event(NULL, 'system', 'auth.session.denied', NULL, NULL, 'denied', '{}'::jsonb)"
                )
            )
        s.rollback()

    # 4. Append-only preserved: UPDATE / DELETE / TRUNCATE denied for agentcloud_app.
    with Session(app_engine) as s:
        for stmt in (
            "UPDATE public.audit_events SET outcome = 'failure'",
            "DELETE FROM public.audit_events",
            "TRUNCATE TABLE public.audit_events",
        ):
            with pytest.raises(ProgrammingError):
                s.execute(text(stmt))
            s.rollback()


# ---------------------------------------------------------------------------
# E-02 / E-04: Atomic logout-all & legacy overload removal
# ---------------------------------------------------------------------------


@_PG_SKIP
def test_atomic_logout_all_and_legacy_overload_absent_e02(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    now = datetime.now(UTC).replace(microsecond=0)

    # 1. Verify legacy 3-arg overload is GONE and only 5-arg overload exists.
    with Session(migrator) as s:
        rows = s.execute(
            text(
                "SELECT pg_catalog.pg_get_function_identity_arguments(p.oid), "
                "pg_catalog.pg_get_userbyid(p.proowner), "
                "pg_catalog.has_function_privilege('public', p.oid, 'EXECUTE'), "
                "pg_catalog.has_function_privilege('agentcloud_auth_sync', p.oid, 'EXECUTE'), "
                "pg_catalog.has_function_privilege('agentcloud_app', p.oid, 'EXECUTE') "
                "FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace "
                "WHERE n.nspname='public' AND p.proname='revoke_all_user_sessions'"
            )
        ).all()
    assert len(rows) == 1
    args, owner, pub_e, sync_e, app_e = rows[0]
    assert args == "p_auth_provider text, p_provider_subject text, p_provider_session_id text, p_authenticated_at timestamp with time zone, p_reason text"
    assert owner == "agentcloud_security_definer"
    assert pub_e is False and sync_e is False and app_e is True

    # 2. Missing local session cannot invoke logout-all.
    tok_missing, _ = _mint(provider, subject=sub, email=em, session_created_at=now)
    with pytest.raises(SessionRevokedError):
        asyncio.run(logout_all_sessions_from_access_token(tok_missing, provider=provider, app_engine=app_engine))

    # 3. Register session A, revoke A, establish newer session B -> stale A cannot logout-all B!
    tok_a, sid_a = _mint(provider, subject=sub, email=em, session_created_at=now)
    asyncio.run(register_session_from_access_token(tok_a, provider=provider, app_engine=app_engine))
    asyncio.run(logout_session_from_access_token(tok_a, provider=provider, app_engine=app_engine))

    tok_b, _ = _mint(provider, subject=sub, email=em, session_created_at=now + timedelta(seconds=1))
    asyncio.run(register_session_from_access_token(tok_b, provider=provider, app_engine=app_engine))

    with pytest.raises(SessionRevokedError):
        asyncio.run(logout_all_sessions_from_access_token(tok_a, provider=provider, app_engine=app_engine))

    # 4. Wrong session ownership & timestamp mismatch rejected.
    _, sub_other, em_other = _create_user(auth_sync_engine)
    tok_other_owner, _ = _mint(provider, subject=sub_other, email=em_other, session_id=sid_a, session_created_at=now)
    with pytest.raises(SessionConflictError):
        asyncio.run(logout_all_sessions_from_access_token(tok_other_owner, provider=provider, app_engine=app_engine))

    # 5. Active session B CAN execute logout-all even if provider global logout fails.
    async def _fail(_tok: str, *, scope: str = "global") -> bool:
        raise AuthProviderUnavailableError("down")

    provider.revoke_provider_session = _fail  # type: ignore[method-assign]
    out = asyncio.run(logout_all_sessions_from_access_token(tok_b, provider=provider, app_engine=app_engine))
    assert out.revoked_active_count == 1
    assert out.local_revoked is True
    assert out.provider_revoked is False


# ---------------------------------------------------------------------------
# Phase 3B.2E HTTP API E2E + connection-pool isolation tests
# ---------------------------------------------------------------------------


@_PG_SKIP
def test_auth_api_e2e_and_pool_isolation(pg_engines) -> None:
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    application = create_app()
    application.dependency_overrides[get_auth_provider] = lambda: provider
    application.dependency_overrides[get_app_engine] = lambda: app_engine
    application.dependency_overrides[get_auth_sync_engine] = lambda: auth_sync_engine
    client = TestClient(application)

    # 1. Missing/malformed bearer token -> 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401

    # 2. User A establishes session -> /me returns User A (no raw tokens leaked).
    sub_a = str(uuid.uuid4())
    em_a = f"api-a-{uuid.uuid4().hex[:8]}@example.test"
    tok_a, sid_a = _mint(provider, subject=sub_a, email=em_a)
    r_sess_a = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_a}"})
    assert r_sess_a.status_code == 200
    body_a = r_sess_a.json()
    assert body_a["user"]["email"] == em_a
    assert body_a["session"]["provider_session_id"] == sid_a
    assert tok_a not in r_sess_a.text

    r_me_a = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_a}"})
    assert r_me_a.status_code == 200
    assert r_me_a.json()["email"] == em_a

    # 3. Sequential User B on pool_size=1 sees User B only (zero User A context leakage).
    sub_b = str(uuid.uuid4())
    em_b = f"api-b-{uuid.uuid4().hex[:8]}@example.test"
    tok_b, _ = _mint(provider, subject=sub_b, email=em_b)
    assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 200
    r_me_b = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_b}"})
    assert r_me_b.status_code == 200
    assert r_me_b.json()["email"] == em_b
    assert r_me_b.json()["id"] != body_a["user"]["id"]

    # 4. Duplicate email collision with distinct subject -> 409 Conflict.
    tok_coll, _ = _mint(provider, subject=str(uuid.uuid4()), email=em_a.upper())
    assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_coll}"}).status_code == 409

    # 5. Logout User A -> immediate 401 on /me and /logout-all replay rejected.
    assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 401
    assert client.post("/api/v1/auth/logout-all", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 401

    # 6. Active User B executes /logout-all -> immediate 401 on /me.
    r_la = client.post("/api/v1/auth/logout-all", headers={"Authorization": f"Bearer {tok_b}"})
    assert r_la.status_code == 200
    assert r_la.json()["revoked_active_count"] == 1
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 401

    # 7. Verify transaction-local context cleared after commit, rollback & exception on same physical connection (EI-R08).
    uid_check = uuid.UUID(body_a["user"]["id"])
    with Session(app_engine) as s:
        conn_id_1 = id(s.connection().connection.dbapi_connection)
        set_transaction_tenant_context(s, user_id=uid_check)
        s.commit()
    with Session(app_engine) as s:
        assert id(s.connection().connection.dbapi_connection) == conn_id_1
        assert s.execute(text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")).scalar_one() is None
        set_transaction_tenant_context(s, user_id=uid_check)
        s.rollback()
    with Session(app_engine) as s:
        assert id(s.connection().connection.dbapi_connection) == conn_id_1
        assert s.execute(text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")).scalar_one() is None
        set_transaction_tenant_context(s, user_id=uid_check)
        try:
            raise RuntimeError("simulated handler error")
        except RuntimeError:
            s.rollback()
    with Session(app_engine) as s:
        assert id(s.connection().connection.dbapi_connection) == conn_id_1
        assert s.execute(text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")).scalar_one() is None

    # 8. Cross-user SELECT on public.users returns 0 rows under FORCE RLS (EI-R08).
    uid_b = uuid.UUID(r_me_b.json()["id"])
    with Session(app_engine) as s:
        set_transaction_tenant_context(s, user_id=uid_check)
        cross_rows = s.execute(
            text("SELECT id FROM public.users WHERE id = :other_id").bindparams(other_id=uid_b)
        ).all()
        assert cross_rows == []
        s.rollback()

    # 9. EI-R02: Verify logout & logout-all audit rows attribute verified user_id.
    migrator = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    try:
        with Session(migrator) as s:
            lo_row = s.execute(
                text(
                    "SELECT actor_type, actor_user_id, target_type, target_id "
                    "FROM public.audit_events "
                    "WHERE event_type = 'auth.logout.succeeded' AND actor_user_id = :uid "
                    "ORDER BY created_at DESC LIMIT 1"
                ).bindparams(uid=uid_check)
            ).one()
            assert lo_row[0] == "user" and lo_row[1] == uid_check and lo_row[2] == "auth_session" and lo_row[3] is not None
            la_row = s.execute(
                text(
                    "SELECT actor_type, actor_user_id, target_type, target_id "
                    "FROM public.audit_events "
                    "WHERE event_type = 'auth.logout_all.succeeded' AND actor_user_id = :uid "
                    "ORDER BY created_at DESC LIMIT 1"
                ).bindparams(uid=uid_b)
            ).one()
            assert la_row[0] == "user" and la_row[1] == uid_b and la_row[2] == "auth_session" and la_row[3] is not None
    finally:
        migrator.dispose()


@_PG_SKIP
def test_compatibility_gate_and_audit_failure_compensation_ei_r03_r06(pg_engines, monkeypatch) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    # EI-R06: Compatibility gate passes for agentcloud_app, fails closed for wrong roles.
    verify_auth_database_compatibility(app_engine)
    with pytest.raises(AuthConfigurationError):
        verify_auth_database_compatibility(migrator)
    with pytest.raises(AuthConfigurationError):
        verify_auth_database_compatibility(auth_sync_engine)

    # EI-R03 / FE-02 / FE-04: If mandatory auth.session.created audit insert fails inside the
    # registration transaction, BOTH roll back atomically — zero unaudited row in auth_sessions!
    provider = LocalTestAuthProvider(environment="test")
    application = create_app()
    application.dependency_overrides[get_auth_provider] = lambda: provider
    application.dependency_overrides[get_app_engine] = lambda: app_engine
    application.dependency_overrides[get_auth_sync_engine] = lambda: auth_sync_engine
    client = TestClient(application)
    assert client.get("/api/health").status_code == 200

    def _fail_audit_in_tx(*args, **kwargs):
        raise AuthAuditPersistenceError("simulated DB audit failure") if False else __import__(
            "sqlalchemy.exc", fromlist=["OperationalError"]
        ).OperationalError("stmt", {}, Exception("audit write failed"))

    monkeypatch.setattr("app.auth.sessions._insert_auth_audit_event_on_session", _fail_audit_in_tx)
    sub_fail = str(uuid.uuid4())
    tok, sid_fail = _mint(provider, subject=sub_fail, email=f"auditfail-{uuid.uuid4().hex[:8]}@example.test")
    resp = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok}"})
    assert resp.status_code == 503
    # Verify directly in PostgreSQL: ZERO session row was committed!
    with Session(migrator) as s:
        cnt = s.execute(
            text(
                "SELECT count(*) FROM public.auth_sessions "
                "WHERE auth_provider = 'local_test' AND provider_session_id = :sid"
            ).bindparams(sid=sid_fail)
        ).scalar_one()
        assert cnt == 0
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


@_PG_SKIP
def test_strict_sql_audit_validation_parity_fe01(pg_engines) -> None:
    _, app_engine, auth_sync_engine = pg_engines
    uid, _, _ = _create_user(auth_sync_engine)
    sid = uuid.uuid4()

    # Valid event with exact enum values succeeds.
    ok_id = record_auth_audit_event_sync(
        app_engine,
        event_type="auth.session.reused",
        outcome="success",
        actor_type="user",
        actor_user_id=uid,
        target_type="auth_session",
        target_id=sid,
        metadata={"provider": "local_test", "session_outcome": "active"},
    )
    assert ok_id is not None

    # Direct SQL rejection of free-text reason_code, bad provider, bad outcome, string http_status,
    # out-of-range revoked_count, nested object, and missing required target_id.
    bad_sqls = [
        "SELECT public.record_auth_audit_event(NULL, 'system', 'auth.session.denied', 'auth_session', NULL, 'denied', '{\"reason_code\":\"arbitrary free text\"}'::jsonb)",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.session.created', 'auth_session', '{sid}'::uuid, 'success', '{{\"provider\":\"evil_idp\"}}'::jsonb)",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.session.created', 'auth_session', '{sid}'::uuid, 'denied', '{{\"provider\":\"local_test\"}}'::jsonb)",
        "SELECT public.record_auth_audit_event(NULL, 'system', 'auth.session.denied', 'auth_session', NULL, 'denied', '{\"http_status\":\"401\"}'::jsonb)",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.logout_all.succeeded', 'auth_session', '{sid}'::uuid, 'success', pg_catalog.jsonb_build_object('revoked_count', 999999))",
        "SELECT public.record_auth_audit_event(NULL, 'system', 'auth.session.denied', 'auth_session', NULL, 'denied', pg_catalog.jsonb_build_object('reason_code', pg_catalog.jsonb_build_object('nested', 1)))",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.session.created', 'auth_session', NULL, 'success', '{{\"provider\":\"local_test\"}}'::jsonb)",
    ]
    # FC-E02: Direct SQL NULL actor_type/outcome/event_type/metadata, blank strings,
    # missing required metadata, empty metadata, and JSON null values all fail closed with SQLSTATE 22023.
    fc_e02_bad_sqls = [
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, NULL, 'auth.session.created', 'auth_session', '{sid}'::uuid, 'success', pg_catalog.jsonb_build_object('provider', 'local_test', 'session_outcome', 'active'))",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, '   ', 'auth.session.created', 'auth_session', '{sid}'::uuid, 'success', pg_catalog.jsonb_build_object('provider', 'local_test', 'session_outcome', 'active'))",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.session.created', 'auth_session', '{sid}'::uuid, NULL, pg_catalog.jsonb_build_object('provider', 'local_test', 'session_outcome', 'active'))",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', NULL, 'auth_session', '{sid}'::uuid, 'success', pg_catalog.jsonb_build_object('provider', 'local_test', 'session_outcome', 'active'))",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.session.created', 'auth_session', '{sid}'::uuid, 'success', NULL)",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.session.created', 'auth_session', '{sid}'::uuid, 'success', '{{}}'::jsonb)",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.session.created', 'auth_session', '{sid}'::uuid, 'success', pg_catalog.jsonb_build_object('provider', 'local_test'))",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.session.created', 'auth_session', '{sid}'::uuid, 'success', pg_catalog.jsonb_build_object('provider', 'local_test', 'session_outcome', NULL))",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.identity.synced', 'user', '{uid}'::uuid, 'success', '{{}}'::jsonb)",
        f"SELECT public.record_auth_audit_event('{uid}'::uuid, 'user', 'auth.logout_all.succeeded', 'auth_session', '{sid}'::uuid, 'success', pg_catalog.jsonb_build_object('revoked_count', 1))",
        "SELECT public.record_auth_audit_event(NULL, 'system', 'auth.session.denied', 'auth_session', NULL, 'denied', '{}'::jsonb)",
    ]
    with Session(app_engine) as s:
        for stmt in bad_sqls + fc_e02_bad_sqls:
            with pytest.raises(DataError) as exc_info:
                s.execute(text(stmt))
            assert (getattr(exc_info.value.orig, "sqlstate", None) or getattr(exc_info.value.orig, "pgcode", None)) == "22023"
            s.rollback()

    # Python parity: missing required metadata raises ValueError before DB call.
    with pytest.raises(ValueError, match="Missing required auth audit metadata"):
        record_auth_audit_event_sync(
            app_engine,
            event_type="auth.session.created",
            outcome="success",
            actor_type="user",
            actor_user_id=uid,
            target_type="auth_session",
            target_id=sid,
            metadata={"provider": "local_test"},
        )


@_PG_SKIP
def test_concurrent_logout_all_and_lock_wait_revocation_ei_r07(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    now = datetime.now(UTC).replace(microsecond=0)

    # 1. Two simultaneous logout-all calls with same initiating session -> exactly 1 succeeds, 1 fails closed.
    tok, _ = _mint(provider, subject=sub, email=em, session_created_at=now)
    asyncio.run(register_session_from_access_token(tok, provider=provider, app_engine=app_engine))
    barrier = threading.Barrier(2)

    def _run_la(_: int) -> str:
        barrier.wait()
        try:
            asyncio.run(logout_all_sessions_from_access_token(tok, provider=provider, app_engine=app_engine))
            return "ok"
        except SessionRevokedError:
            return "revoked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(_run_la, range(2)))
    assert outcomes == ["ok", "revoked"]

    with Session(migrator) as s:
        cutoff_after = s.execute(
            text("SELECT session_revoked_after FROM public.users WHERE id = :uid").bindparams(uid=uid)
        ).scalar_one()

    # 2. Revocation occurring while logout-all waits for user-row lock -> fails closed, cutoff unchanged.
    post_cutoff_2 = cutoff_after.replace(microsecond=0) + timedelta(seconds=1)
    tok2, _ = _mint(provider, subject=sub, email=em, session_created_at=post_cutoff_2)
    asyncio.run(register_session_from_access_token(tok2, provider=provider, app_engine=app_engine))
    lock_conn = migrator.connect()
    tx = lock_conn.begin()
    try:
        lock_conn.execute(text("SELECT id FROM public.users WHERE id = :uid FOR UPDATE").bindparams(uid=uid))
        lock_conn.execute(
            text(
                "UPDATE public.auth_sessions SET status = 'revoked', revoked_at = pg_catalog.clock_timestamp() "
                "WHERE user_id = :uid AND status = 'active'"
            ).bindparams(uid=uid)
        )
        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(
                lambda: asyncio.run(
                    logout_all_sessions_from_access_token(tok2, provider=provider, app_engine=app_engine)
                )
            )
            time.sleep(0.1)
            tx.commit()
            with pytest.raises(SessionRevokedError):
                fut.result()
    finally:
        lock_conn.close()

    with Session(migrator) as s:
        cutoff_unchanged = s.execute(
            text("SELECT session_revoked_after FROM public.users WHERE id = :uid").bindparams(uid=uid)
        ).scalar_one()
    assert cutoff_unchanged == cutoff_after

    # 3. Timestamp mismatch & expired initiating session rejected by logout-all.
    post_cutoff_3 = post_cutoff_2 + timedelta(seconds=1)
    tok3, sid3 = _mint(provider, subject=sub, email=em, session_created_at=post_cutoff_3)
    asyncio.run(register_session_from_access_token(tok3, provider=provider, app_engine=app_engine))
    tok3_bad_ts, _ = _mint(provider, subject=sub, email=em, session_id=sid3, session_created_at=post_cutoff_3 + timedelta(seconds=1))
    with pytest.raises(SessionConflictError):
        asyncio.run(logout_all_sessions_from_access_token(tok3_bad_ts, provider=provider, app_engine=app_engine))

    old = now - timedelta(days=8)
    exp_sid = str(uuid.uuid4())
    with Session(migrator) as s:
        s.execute(
            text(
                "INSERT INTO public.auth_sessions "
                "(user_id, auth_provider, provider_session_id, status, authenticated_at, expires_at) "
                "VALUES (:uid, 'local_test', :sid, 'active', :a, :e)"
            ).bindparams(uid=uid, sid=exp_sid, a=old, e=old + timedelta(days=7))
        )
        s.commit()
    tok_exp, _ = _mint(provider, subject=sub, email=em, session_id=exp_sid, session_created_at=old)
    with pytest.raises(SessionExpiredError):
        asyncio.run(logout_all_sessions_from_access_token(tok_exp, provider=provider, app_engine=app_engine))


@_PG_SKIP
def test_fc_e01_and_e04_mandatory_audit_reuse_logout_and_override(pg_engines, monkeypatch) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid_a, sub_a, em_a = _create_user(auth_sync_engine)
    uid_b, sub_b, em_b = _create_user(auth_sync_engine)

    # 1. FC-E01: register_session_from_access_token has no emit_audit bypass parameter
    #    and unconditionally persists auth.session.created then auth.session.reused.
    import inspect
    assert "emit_audit" not in inspect.signature(register_session_from_access_token).parameters
    tok_a, _ = _mint(provider, subject=sub_a, email=em_a)
    rec1 = asyncio.run(register_session_from_access_token(tok_a, provider=provider, app_engine=app_engine))
    rec2 = asyncio.run(register_session_from_access_token(tok_a, provider=provider, app_engine=app_engine))
    assert rec1.session_id == rec2.session_id
    with Session(migrator) as s:
        evts = s.execute(
            text(
                "SELECT event_type FROM public.audit_events "
                "WHERE actor_user_id = :uid AND target_id = :sid ORDER BY created_at ASC"
            ).bindparams(uid=uid_a, sid=rec1.session_id)
        ).scalars().all()
        assert "auth.session.created" in evts and "auth.session.reused" in evts

    # 2. FC-E04: Failed audit during existing-session reuse raises AuthAuditPersistenceError
    #    and does NOT commit another auth.session.reused row.
    orig_insert = __import__("app.auth.audit", fromlist=["_insert_auth_audit_event_on_session"])._insert_auth_audit_event_on_session
    def _fail_reuse(*args, **kwargs):
        if kwargs.get("event_type") == "auth.session.reused":
            raise __import__("sqlalchemy.exc", fromlist=["OperationalError"]).OperationalError(
                "stmt", {}, Exception("simulated reuse audit outage")
            )
        return orig_insert(*args, **kwargs)
    monkeypatch.setattr("app.auth.sessions._insert_auth_audit_event_on_session", _fail_reuse)
    with pytest.raises(AuthAuditPersistenceError):
        asyncio.run(register_session_from_access_token(tok_a, provider=provider, app_engine=app_engine))
    monkeypatch.setattr("app.auth.sessions._insert_auth_audit_event_on_session", orig_insert)
    with Session(migrator) as s:
        reuse_cnt = s.execute(
            text(
                "SELECT count(*) FROM public.audit_events "
                "WHERE event_type = 'auth.session.reused' AND target_id = :sid"
            ).bindparams(sid=rec1.session_id)
        ).scalar_one()
        assert reuse_cnt == 1

    # 3. FC-E04: Client identity override headers/body cannot impersonate User B.
    application = create_app()
    application.dependency_overrides[get_auth_provider] = lambda: provider
    application.dependency_overrides[get_app_engine] = lambda: app_engine
    application.dependency_overrides[get_auth_sync_engine] = lambda: auth_sync_engine
    client = TestClient(application)
    r_me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tok_a}", "X-User-Id": str(uid_b)},
    )
    assert r_me.status_code == 200
    assert r_me.json()["id"] == str(uid_a)

    # 4. FC-E04: Logout audit storage failure preserves committed local revocation.
    tok_b, _ = _mint(provider, subject=sub_b, email=em_b)
    r_sb = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_b}"})
    assert r_sb.status_code == 200
    async def _fail_standalone_audit(*args, **kwargs):
        return None
    monkeypatch.setattr("app.api.v1.auth.emit_auth_audit_event", _fail_standalone_audit)
    r_lo = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {tok_b}", "X-User-Id": str(uid_a)},
        json={"user_id": str(uid_a)},
    )
    assert r_lo.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 200
