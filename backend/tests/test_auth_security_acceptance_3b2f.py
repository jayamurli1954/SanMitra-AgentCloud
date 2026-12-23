"""Phase 3B.2F consolidated authentication security acceptance tests (F-A01 through F-A07)."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import logging
import os
import threading
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.auth.audit import _insert_auth_audit_event_on_session
from app.auth.dependencies import get_auth_provider
from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.provider import AuthConfigurationError, VerifiedClaims, VerifiedUserState
from app.auth.request_context import (
    get_app_engine,
    get_auth_sync_engine,
    get_authenticated_db_session,
    verify_auth_database_compatibility,
)
from app.auth.sessions import (
    SessionConflictError,
    SessionExpiredError,
    SessionRevokedError,
    logout_all_sessions_from_access_token,
    register_session_from_access_token,
)
from app.auth.sync import AccountDisabledError, _verify_auth_sync_role_on_session
from app.db.context import set_transaction_tenant_context
from app.main import create_app

MIGRATOR_URL = os.environ.get("POSTGRES_TEST_MIGRATOR_URL")
APP_URL = os.environ.get("POSTGRES_TEST_APP_URL")
AUTH_SYNC_URL = os.environ.get("POSTGRES_TEST_AUTH_SYNC_URL")

# CI-03: Fail if running in CI with missing database configuration
if os.getenv("CI") == "true" and not (MIGRATOR_URL and APP_URL and AUTH_SYNC_URL):
    raise RuntimeError(
        "CI=true requires POSTGRES_TEST_MIGRATOR_URL, POSTGRES_TEST_APP_URL, and "
        "POSTGRES_TEST_AUTH_SYNC_URL; PostgreSQL tests must not be skipped in CI."
    )

_PG_READY = bool(MIGRATOR_URL and APP_URL and AUTH_SYNC_URL)
_PG_SKIP = pytest.mark.skipif(not _PG_READY, reason="PostgreSQL test URLs not configured")


@pytest.fixture()
def pg_engines():
    migrator = create_engine(MIGRATOR_URL, pool_pre_ping=True, pool_size=4)
    app_engine = create_engine(APP_URL, pool_pre_ping=True, pool_size=4)
    auth_sync_engine = create_engine(AUTH_SYNC_URL, pool_pre_ping=True, pool_size=2)
    try:
        yield migrator, app_engine, auth_sync_engine
    finally:
        migrator.dispose()
        app_engine.dispose()
        auth_sync_engine.dispose()


def _create_user(auth_sync_engine, *, email_verified: bool = True):
    subject = str(uuid.uuid4())
    email = f"fa-{uuid.uuid4().hex[:8]}@example.test"
    with Session(auth_sync_engine) as s:
        _verify_auth_sync_role_on_session(s)
        uid = s.execute(
            text(
                "SELECT public.upsert_identity_user('local_test', :s, :e, 'FA User', :ev)"
            ).bindparams(s=subject, e=email, ev=email_verified)
        ).scalar_one()
        s.commit()
    return uid, subject, email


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


def _build_client(provider, app_engine, auth_sync_engine) -> TestClient:
    application = create_app()
    application.dependency_overrides[get_auth_provider] = lambda: provider
    application.dependency_overrides[get_app_engine] = lambda: app_engine
    application.dependency_overrides[get_auth_sync_engine] = lambda: auth_sync_engine
    return TestClient(application)


@_PG_SKIP
def test_fa01_concurrent_session_visibility_before_commit(pg_engines) -> None:
    """F-A01: Session row and mandatory audit row are invisible to other connections until commit."""
    migrator, app_engine, auth_sync_engine = pg_engines
    uid, sub, _ = _create_user(auth_sync_engine)
    provider_sid = str(uuid.uuid4())
    auth_at = datetime.now(UTC).replace(microsecond=0)

    inserted_evt = threading.Event()
    release_commit_evt = threading.Event()

    def _writer_tx() -> uuid.UUID:
        with Session(app_engine) as ws:
            row = ws.execute(
                text(
                    "SELECT session_id, user_id, session_status, outcome "
                    "FROM public.register_auth_session('local_test', :sub, :sid, :a, 604800)"
                ).bindparams(sub=sub, sid=provider_sid, a=auth_at)
            ).one()
            session_id = row[0]
            assert row[2] == "active" and row[3] == "created"
            _insert_auth_audit_event_on_session(
                ws,
                event_type="auth.session.created",
                outcome="success",
                actor_type="user",
                actor_user_id=uid,
                target_type="auth_session",
                target_id=session_id,
                metadata={"provider": "local_test", "session_outcome": "active"},
            )
            inserted_evt.set()
            assert release_commit_evt.wait(timeout=5.0)
            ws.commit()
            return session_id

    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(_writer_tx)
        assert inserted_evt.wait(timeout=5.0)

        # While writer transaction is uncommitted, a second connection sees ZERO session & ZERO audit rows
        # and resolve_active_session cannot authorize it.
        with Session(migrator) as rs:
            sess_before = rs.execute(
                text(
                    "SELECT count(*) FROM public.auth_sessions "
                    "WHERE auth_provider = 'local_test' AND provider_session_id = :sid"
                ).bindparams(sid=provider_sid)
            ).scalar_one()
            audit_before = rs.execute(
                text(
                    "SELECT count(*) FROM public.audit_events "
                    "WHERE event_type = 'auth.session.created' AND actor_user_id = :uid"
                ).bindparams(uid=uid)
            ).scalar_one()
            assert sess_before == 0
            assert audit_before == 0
        with Session(app_engine) as app_rs:
            res_before = app_rs.execute(
                text(
                    "SELECT session_id FROM public.resolve_active_session('local_test', :sub, :sid)"
                ).bindparams(sub=sub, sid=provider_sid)
            ).one_or_none()
            assert res_before is None

        release_commit_evt.set()
        committed_sid = fut.result(timeout=5.0)

    # After commit, BOTH session and audit rows are visible simultaneously.
    with Session(migrator) as rs:
        sess_after = rs.execute(
            text("SELECT count(*) FROM public.auth_sessions WHERE id = :sid").bindparams(sid=committed_sid)
        ).scalar_one()
        audit_after = rs.execute(
            text(
                "SELECT count(*) FROM public.audit_events "
                "WHERE event_type = 'auth.session.created' AND target_id = :sid"
            ).bindparams(sid=committed_sid)
        ).scalar_one()
        assert sess_after == 1
        assert audit_after == 1


@_PG_SKIP
def test_fa02_auth_denial_during_audit_storage_outage(pg_engines, monkeypatch, caplog) -> None:
    """F-A02: Audit storage outage never converts authentication denial into authorization."""
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    tok_valid, _ = _mint(provider, subject=sub, email=em)
    client = _build_client(provider, app_engine, auth_sync_engine)
    assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_valid}"}).status_code == 200

    def _boom_audit(*args, **kwargs):
        raise OperationalError("SELECT record_auth_audit_event", {}, Exception("simulated audit outage"))

    monkeypatch.setattr("app.auth.audit._insert_auth_audit_event_on_session", _boom_audit)

    with caplog.at_level(logging.ERROR, logger="agentcloud.auth.audit"):
        # Invalid token stays 401 even when denial audit write fails.
        r_bad = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-jwt"})
        assert r_bad.status_code == 401
        assert any("auth_audit_persist_failed" in rec.message for rec in caplog.records)

        # Logout still commits local revocation even when audit storage fails.
        r_lo = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {tok_valid}"})
        assert r_lo.status_code == 200
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_valid}"}).status_code == 401

    with Session(migrator) as s:
        st = s.execute(
            text("SELECT status FROM public.auth_sessions WHERE user_id = :uid").bindparams(uid=uid)
        ).scalar_one()
        assert st == "revoked"


@_PG_SKIP
def test_fa03_cancellation_and_connection_cleanup(pg_engines) -> None:
    """F-A03: Asyncio cancellation rolls back cleanly and leaks zero app.current_user_id on pool reuse."""
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    tok, _ = _mint(provider, subject=sub, email=em)
    rec = asyncio.run(register_session_from_access_token(tok, provider=provider, app_engine=app_engine))

    single_pool = create_engine(APP_URL, pool_size=1, max_overflow=0, pool_pre_ping=True)
    try:
        from app.auth.request_context import AuthenticatedContext

        entered = threading.Event()
        conn_ids: list[int] = []

        async def _cancellable_request():
            gen = get_authenticated_db_session(
                ctx=AuthenticatedContext(session=rec), app_engine=single_pool
            )
            db = next(gen)
            try:
                conn_ids.append(id(db.connection().connection.dbapi_connection))
                val = db.execute(
                    text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")
                ).scalar_one()
                assert val == str(uid)
                entered.set()
                await asyncio.sleep(10)
            except BaseException as exc:
                gen.throw(exc)
            finally:
                try:
                    next(gen)
                except StopIteration:
                    pass

        async def _run():
            task = asyncio.create_task(_cancellable_request())
            while not entered.is_set():
                await asyncio.sleep(0.01)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        asyncio.run(_run())

        # Subsequent checkout of the exact same physical DBAPI connection has NULL identity.
        with Session(single_pool) as s:
            assert id(s.connection().connection.dbapi_connection) == conn_ids[0]
            leaked = s.execute(
                text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")
            ).scalar_one()
            assert leaked is None
    finally:
        single_pool.dispose()


@_PG_SKIP
def test_fa04_concurrent_authenticated_request_isolation(pg_engines) -> None:
    """F-A04: Concurrent requests for two users stay strictly isolated under PostgreSQL FORCE RLS."""
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid_a, sub_a, em_a = _create_user(auth_sync_engine)
    uid_b, sub_b, em_b = _create_user(auth_sync_engine)
    tok_a, _ = _mint(provider, subject=sub_a, email=em_a)
    tok_b, _ = _mint(provider, subject=sub_b, email=em_b)

    client = _build_client(provider, app_engine, auth_sync_engine)
    assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 200
    assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 200

    barrier = threading.Barrier(8)

    def _hit(idx: int) -> tuple[str, int, str | None]:
        barrier.wait()
        if idx % 2 == 0:
            r = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {tok_a}", "X-User-Id": str(uid_b)},
            )
            return str(uid_a), r.status_code, r.json().get("id")
        r = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tok_b}", "X-User-Id": str(uid_a)},
        )
        return str(uid_b), r.status_code, r.json().get("id")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_hit, range(8)))
    for expected_uid, code, actual_uid in results:
        assert code == 200
        assert actual_uid == expected_uid

    # Direct RLS check on pool reuse after concurrent traffic: clean context & cross-user SELECT denied.
    with Session(app_engine) as s:
        assert (
            s.execute(
                text("SELECT NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')")
            ).scalar_one()
            is None
        )
        set_transaction_tenant_context(s, user_id=uid_a)
        assert (
            s.execute(text("SELECT id FROM public.users WHERE id = :other").bindparams(other=uid_b)).all()
            == []
        )
        s.rollback()


@_PG_SKIP
def test_fa05_database_compatibility_gate_covers_0006(pg_engines, monkeypatch) -> None:
    """F-A05: Compatibility gate checks all 5 security functions, absence of legacy 3-arg, and 0006 contract."""
    migrator, app_engine, auth_sync_engine = pg_engines
    verify_auth_database_compatibility(app_engine)

    with pytest.raises(AuthConfigurationError):
        verify_auth_database_compatibility(migrator)
    with pytest.raises(AuthConfigurationError):
        verify_auth_database_compatibility(auth_sync_engine)

    # Simulate missing 0006 contract in an isolated downgrade check ONLY on a savepoint/fake scalar.
    provider = LocalTestAuthProvider(environment="test")
    client = _build_client(provider, app_engine, auth_sync_engine)
    assert client.get("/api/health").status_code == 200

    def _fake_incompatible(*args, **kwargs):
        raise AuthConfigurationError("simulated missing 20261214_0006 contract")

    monkeypatch.setattr("app.auth.request_context.verify_auth_database_compatibility", _fake_incompatible)
    r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer placeholder"})
    assert r.status_code == 503
    assert client.get("/api/health").status_code == 200


@_PG_SKIP
def test_fa06_operational_logs_redact_secrets_and_tokens(pg_engines, caplog) -> None:
    """F-A06: Captured logs contain zero raw tokens, Authorization headers, or DB credentials."""
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    _, sub, em = _create_user(auth_sync_engine)
    tok, _ = _mint(provider, subject=sub, email=em)
    sentinel_bad = "SYNTHETIC_SECRET_TOKEN_DO_NOT_LOG_987654"
    db_pw = make_url(APP_URL).password or ""

    client = _build_client(provider, app_engine, auth_sync_engine)
    with caplog.at_level(logging.DEBUG):
        assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sentinel_bad}"}).status_code == 401
        assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {tok}"}).status_code == 200

    all_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert tok not in all_logs
    assert sentinel_bad not in all_logs
    assert f"Bearer {tok}" not in all_logs
    if db_pw:
        assert db_pw not in all_logs


@_PG_SKIP
def test_fa07_logout_all_account_eligibility_and_ownership(pg_engines) -> None:
    """F-A07: Disabled, suspended, unverified, revoked, expired, missing & wrong-owner logout-all fail closed."""
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    _, sub_other, em_other = _create_user(auth_sync_engine)
    now = datetime.now(UTC).replace(microsecond=0)

    # Active session for cutoff-preservation assertions.
    tok_active, sid_active = _mint(provider, subject=sub, email=em, session_created_at=now)
    asyncio.run(register_session_from_access_token(tok_active, provider=provider, app_engine=app_engine))

    # 1. Missing initiating session.
    tok_missing, _ = _mint(provider, subject=sub, email=em, session_created_at=now)
    with pytest.raises(SessionRevokedError):
        asyncio.run(logout_all_sessions_from_access_token(tok_missing, provider=provider, app_engine=app_engine))

    # 2. Wrong-owner session ID mismatch.
    tok_wrong_owner, _ = _mint(provider, subject=sub_other, email=em_other, session_id=sid_active, session_created_at=now)
    with pytest.raises(SessionConflictError):
        asyncio.run(logout_all_sessions_from_access_token(tok_wrong_owner, provider=provider, app_engine=app_engine))

    # 3. Wrong authenticated_at timestamp.
    tok_wrong_ts, _ = _mint(provider, subject=sub, email=em, session_id=sid_active, session_created_at=now + timedelta(seconds=1))
    with pytest.raises(SessionConflictError):
        asyncio.run(logout_all_sessions_from_access_token(tok_wrong_ts, provider=provider, app_engine=app_engine))

    # 4. Expired initiating session.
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

    # 5. Disabled, deleted & unverified accounts rejected; cutoff remains NULL.
    with Session(migrator) as s:
        s.execute(text("UPDATE public.users SET status = 'suspended' WHERE id = :uid").bindparams(uid=uid))
        s.commit()
    with pytest.raises(AccountDisabledError):
        asyncio.run(logout_all_sessions_from_access_token(tok_active, provider=provider, app_engine=app_engine))

    with Session(migrator) as s:
        s.execute(text("UPDATE public.users SET status = 'deleted' WHERE id = :uid").bindparams(uid=uid))
        s.commit()
    with pytest.raises(AccountDisabledError):
        asyncio.run(logout_all_sessions_from_access_token(tok_active, provider=provider, app_engine=app_engine))

    with Session(migrator) as s:
        s.execute(
            text("UPDATE public.users SET status = 'active', email_verified = false WHERE id = :uid").bindparams(uid=uid)
        )
        s.commit()
    with pytest.raises(AccountDisabledError):
        asyncio.run(logout_all_sessions_from_access_token(tok_active, provider=provider, app_engine=app_engine))

    # Cutoff was never advanced by any rejected call.
    with Session(migrator) as s:
        cutoff = s.execute(
            text("SELECT session_revoked_after FROM public.users WHERE id = :uid").bindparams(uid=uid)
        ).scalar_one()
        assert cutoff is None


@_PG_SKIP
def test_faf01_real_postgres_audit_rejection_end_to_end(pg_engines, caplog) -> None:
    """FA-F01: Real PostgreSQL BEFORE INSERT trigger rejects audit_events writes (SQLSTATE 53300)."""
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    uid_la, sub_la, em_la = _create_user(auth_sync_engine)
    client = _build_client(provider, app_engine, auth_sync_engine)

    # Establish valid sessions for logout and logout-all BEFORE activating the PG audit outage.
    tok_lo, sid_lo = _mint(provider, subject=sub, email=em)
    assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_lo}"}).status_code == 200
    tok_la, sid_la = _mint(provider, subject=sub_la, email=em_la)
    assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_la}"}).status_code == 200

    # Create a real PostgreSQL trigger on agentcloud_test ONLY (dropped in finally).
    with Session(migrator) as s:
        s.execute(
            text(
                """
                CREATE OR REPLACE FUNCTION public._test_fail_audit_insert()
                RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'REAL_PG_AUDIT_OUTAGE' USING ERRCODE = '53300';
                END;
                $$;
                DROP TRIGGER IF EXISTS trg_test_fail_audit_insert ON public.audit_events;
                CREATE TRIGGER trg_test_fail_audit_insert
                BEFORE INSERT ON public.audit_events
                FOR EACH ROW EXECUTE FUNCTION public._test_fail_audit_insert();
                """
            )
        )
        s.commit()

    try:
        with caplog.at_level(logging.ERROR, logger="agentcloud.auth.audit"):
            # 1. Invalid JWT stays 401 and emits sanitized alert.
            assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid-jwt"}).status_code == 401
            assert any("auth_audit_persist_failed" in r.message for r in caplog.records)

            # 2. New session registration fails 503 with ZERO unaudited rows committed in PostgreSQL.
            tok_new, sid_new = _mint(provider, subject=sub, email=em)
            r_new = client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok_new}"})
            assert r_new.status_code == 503
            with Session(migrator) as rs:
                assert (
                    rs.execute(
                        text(
                            "SELECT count(*) FROM public.auth_sessions "
                            "WHERE auth_provider = 'local_test' AND provider_session_id = :sid"
                        ).bindparams(sid=sid_new)
                    ).scalar_one()
                    == 0
                )

            # 3. Logout commits local revocation despite real PG audit rejection.
            assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {tok_lo}"}).status_code == 200
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_lo}"}).status_code == 401
            with Session(migrator) as rs:
                assert (
                    rs.execute(
                        text(
                            "SELECT status FROM public.auth_sessions "
                            "WHERE auth_provider = 'local_test' AND provider_session_id = :sid"
                        ).bindparams(sid=sid_lo)
                    ).scalar_one()
                    == "revoked"
                )

            # 4. Logout-all commits local revocation & cutoff despite real PG audit rejection.
            assert client.post("/api/v1/auth/logout-all", headers={"Authorization": f"Bearer {tok_la}"}).status_code == 200
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_la}"}).status_code == 401
            with Session(migrator) as rs:
                cutoff = rs.execute(
                    text("SELECT session_revoked_after FROM public.users WHERE id = :uid").bindparams(uid=uid_la)
                ).scalar_one()
                assert cutoff is not None
    finally:
        with Session(migrator) as s:
            s.execute(text("DROP TRIGGER IF EXISTS trg_test_fail_audit_insert ON public.audit_events"))
            s.execute(text("DROP FUNCTION IF EXISTS public._test_fail_audit_insert()"))
            s.commit()


@_PG_SKIP
def test_faf02_real_db_compatibility_states(pg_engines) -> None:
    """FA-F02: Real verify_auth_database_compatibility() tested against real PG16 incompatible states."""
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    client = _build_client(provider, app_engine, auth_sync_engine)

    # 1. Valid 20261214_0006 state passes.
    verify_auth_database_compatibility(app_engine)

    # 2. Wrong runtime roles fail closed.
    with pytest.raises(AuthConfigurationError):
        verify_auth_database_compatibility(migrator)
    with pytest.raises(AuthConfigurationError):
        verify_auth_database_compatibility(auth_sync_engine)

    # 3. Unavailable DB fails closed.
    bad_engine = create_engine("postgresql+psycopg://agentcloud_app:invalid@127.0.0.1:1/agentcloud_test")
    try:
        with pytest.raises(AuthConfigurationError):
            verify_auth_database_compatibility(bad_engine)
    finally:
        bad_engine.dispose()

    # 4. Real least-privilege check: even migrator cannot REVOKE EXECUTE on definer-owned audit fn directly.
    from sqlalchemy.exc import ProgrammingError

    with Session(migrator) as s:
        with pytest.raises(ProgrammingError):
            s.execute(
                text(
                    "REVOKE EXECUTE ON FUNCTION "
                    "public.record_auth_audit_event(uuid, text, text, text, uuid, text, jsonb) FROM agentcloud_app"
                )
            )
        s.rollback()

    # 5. Real downgrade to 20261214_0005 on agentcloud_test ONLY -> rejected by real verifier & HTTP 503.
    from alembic import command
    from alembic.config import Config

    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = MIGRATOR_URL
    cfg = Config()
    cfg.set_main_option("script_location", "migrations")
    cfg.set_main_option("path_separator", "os")
    try:
        command.downgrade(cfg, "20261214_0005")
        with pytest.raises(AuthConfigurationError, match="20261214_0006"):
            verify_auth_database_compatibility(app_engine)
        assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer placeholder"}).status_code == 503
        assert client.get("/api/health").status_code == 200
    finally:
        command.upgrade(cfg, "head")
        if prev_db_url is not None:
            os.environ["DATABASE_URL"] = prev_db_url
        else:
            os.environ.pop("DATABASE_URL", None)

    # Confirm 20261214_0006 restored cleanly.
    verify_auth_database_compatibility(app_engine)


@_PG_SKIP
def test_faf03_extended_log_redaction_matrix(pg_engines, monkeypatch, caplog) -> None:
    """FA-F03: Logs contain zero synthetic tokens, passwords, or secrets across failure & logout-all paths."""
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    _, sub, em = _create_user(auth_sync_engine)
    tok, _ = _mint(provider, subject=sub, email=em)
    sentinel_bad = "SYNTH_BAD_ACCESS_TOKEN_FA_F03"
    sentinel_pw = "SYNTH_DB_SECRET_PW_FA_F03"
    db_pw = make_url(APP_URL).password or ""
    client = _build_client(provider, app_engine, auth_sync_engine)

    with caplog.at_level(logging.DEBUG):
        # Success + logout-all
        assert client.post("/api/v1/auth/session", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
        assert client.post("/api/v1/auth/logout-all", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
        # Invalid token
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sentinel_bad}"}).status_code == 401
        # Audit failure with synthetic secret inside exception message
        def _fail_audit_secret(*args, **kwargs):
            raise OperationalError("stmt", {}, Exception(f"password={sentinel_pw} token={tok}"))

        monkeypatch.setattr("app.auth.audit._insert_auth_audit_event_on_session", _fail_audit_secret)
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {sentinel_bad}"}).status_code == 401

    all_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    for secret in (tok, sentinel_bad, sentinel_pw, f"Bearer {tok}"):
        assert secret not in all_logs
    if db_pw:
        assert db_pw not in all_logs
