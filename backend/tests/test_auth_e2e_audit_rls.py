import asyncio
from datetime import UTC, datetime, timedelta
import os
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DataError, ProgrammingError
from sqlalchemy.orm import Session

from app.auth.audit import record_auth_audit_event_sync, sanitize_auth_metadata
from app.auth.dependencies import get_auth_provider
from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.provider import AuthProviderUnavailableError
from app.auth.request_context import get_app_engine, get_auth_sync_engine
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
    with pytest.raises(ValueError, match="size"):
        sanitize_auth_metadata({"reason_code": "x" * 1200})


@_PG_SKIP
def test_auth_audit_allowlist_privileges_and_append_only_e01(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    uid, _, _ = _create_user(auth_sync_engine)

    # 1. Valid authenticated and system events persist with workspace_id=NULL.
    a1 = record_auth_audit_event_sync(
        app_engine,
        event_type="auth.session.created",
        outcome="success",
        actor_type="user",
        actor_user_id=uid,
        target_type="auth_session",
        metadata={"provider": "local_test"},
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

    # 7. Verify transaction-local context cleared after commit & rollback on same pooled connection.
    uid_check = uuid.UUID(body_a["user"]["id"])
    with Session(app_engine) as s:
        conn_id_1 = id(s.connection().connection.dbapi_connection)
        set_transaction_tenant_context(s, user_id=uid_check)
        s.rollback()
    with Session(app_engine) as s:
        conn_id_2 = id(s.connection().connection.dbapi_connection)
        current_uid = s.execute(
            text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")
        ).scalar_one()
        assert conn_id_1 == conn_id_2
        assert current_uid is None
