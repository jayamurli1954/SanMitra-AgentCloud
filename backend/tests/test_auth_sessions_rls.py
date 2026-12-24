import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import os
import threading
import time
import uuid

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DataError, DBAPIError, IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.provider import (
    AuthConfigurationError,
    AuthProviderUnavailableError,
    InvalidTokenError,
)
from app.auth.sessions import (
    ActiveSessionRecord,
    LogoutAllResult,
    SessionConflictError,
    SessionExpiredError,
    SessionRetryableError,
    SessionRevocationResult,
    SessionRevokedError,
    _require_canonical_session_created_at,
    _translate_db_error,
    logout_all_sessions_from_access_token,
    logout_session_from_access_token,
    register_session_from_access_token,
    resolve_session_from_access_token,
    verify_session_runtime_role,
)
from app.auth.sync import AccountDisabledError, EmailNotVerifiedError
from app.core.config import Settings, validate_auth_settings
from app.db.models import AuthSession, User
from app.main import app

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
            raise RuntimeError(
                f"{_label} must target the disposable 'agentcloud_test' database, got {_db_name!r}"
            )

_PG_SKIP = pytest.mark.skipif(
    not MIGRATOR_URL or not APP_URL or not AUTH_SYNC_URL,
    reason="POSTGRES_TEST_MIGRATOR_URL, POSTGRES_TEST_APP_URL, and POSTGRES_TEST_AUTH_SYNC_URL are not configured",
)


@pytest.fixture(scope="module")
def pg_engines():
    migrator = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    app_engine = create_engine(APP_URL, pool_size=4, max_overflow=4, pool_pre_ping=True)
    auth_sync_engine = create_engine(AUTH_SYNC_URL, pool_pre_ping=True)
    try:
        yield migrator, app_engine, auth_sync_engine
    finally:
        auth_sync_engine.dispose()
        app_engine.dispose()
        migrator.dispose()


def _create_user(
    auth_sync_engine,
    *,
    provider: str = "local_test",
    subject: str | None = None,
    email: str | None = None,
    email_verified: bool = True,
) -> tuple[uuid.UUID, str, str]:
    sub = subject or str(uuid.uuid4())
    em = email or f"sess-{uuid.uuid4().hex[:10]}@example.test"
    with Session(auth_sync_engine) as session:
        user_id = session.execute(
            text(
                "SELECT public.upsert_identity_user(:p, :s, :e, :n, :v)"
            ).bindparams(p=provider, s=sub, e=em, n="Session User", v=email_verified)
        ).scalar_one()
        session.commit()
    return user_id, sub, em


def _mint(
    provider: LocalTestAuthProvider,
    *,
    subject: str,
    email: str,
    session_id: str | None = None,
    session_created_at: datetime | None = None,
    issued_at: datetime | None = None,
    email_confirmed: bool = True,
    omit_session_created_at: bool = False,
) -> tuple[str, str]:
    sid = session_id or str(uuid.uuid4())
    now = issued_at or datetime.now(UTC).replace(microsecond=0)
    created = (session_created_at or now).astimezone(UTC)
    extra = None
    if omit_session_created_at:
        extra = {"session_created_at": None}
    elif session_created_at is not None:
        extra = {"session_created_at": int(created.timestamp())}
    tok = provider.mint_test_token(
        subject=subject,
        session_id=sid,
        email=email,
        email_confirmed=email_confirmed,
        issued_at=now,
        extra_claims=extra,
    )
    return tok, sid


# ---------------------------------------------------------------------------
# Pure unit / contract tests (no DB required)
# ---------------------------------------------------------------------------


def test_session_settings_hard_cap() -> None:
    s_bad = Settings(auth_provider="local_test", environment="test", auth_session_max_lifetime_seconds=604_801)
    with pytest.raises(ValueError, match="604800"):
        validate_auth_settings(s_bad)
    s_zero = Settings(auth_provider="local_test", environment="test", auth_session_max_lifetime_seconds=0)
    with pytest.raises(ValueError, match="604800"):
        validate_auth_settings(s_zero)


def test_missing_or_future_session_created_at_fails_closed() -> None:
    provider = LocalTestAuthProvider(environment="test")
    sub = str(uuid.uuid4())
    tok_missing, _ = _mint(provider, subject=sub, email="m@example.test", omit_session_created_at=True)
    claims_missing = asyncio.run(provider.verify_access_token(tok_missing))
    with pytest.raises(InvalidTokenError, match="session_created_at"):
        _require_canonical_session_created_at(claims_missing)

    future_ts = datetime.now(UTC) + timedelta(minutes=5)
    tok_future, _ = _mint(
        provider,
        subject=sub,
        email="f@example.test",
        session_created_at=future_ts,
        issued_at=datetime.now(UTC),
    )
    claims_future = asyncio.run(provider.verify_access_token(tok_future))
    with pytest.raises(InvalidTokenError):
        _require_canonical_session_created_at(claims_future)


def test_public_auth_exports_and_no_routes_mounted() -> None:
    import app.auth as auth_pkg

    assert "register_session_from_access_token" in auth_pkg.__all__
    assert "resolve_session_from_access_token" in auth_pkg.__all__
    assert "logout_session_from_access_token" in auth_pkg.__all__
    assert "logout_all_sessions_from_access_token" in auth_pkg.__all__
    assert "_register_session_sync" not in auth_pkg.__all__
    assert "_revoke_session_sync" not in auth_pkg.__all__
    auth_paths = {path for path in app.openapi()["paths"] if path.startswith("/api/v1/auth")}
    assert auth_paths == {
        "/api/v1/auth/session",
        "/api/v1/auth/me",
        "/api/v1/auth/logout",
        "/api/v1/auth/logout-all",
    }


# ---------------------------------------------------------------------------
# PostgreSQL 16 integration & security tests (agentcloud_test only)
# ---------------------------------------------------------------------------


@_PG_SKIP
def test_migration_model_parity_and_privileges_sd_r08_sd_r09(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    # 1. Verify runtime role check passes on agentcloud_app and fails on migrator/auth_sync.
    verify_session_runtime_role(app_engine)
    with pytest.raises(AuthConfigurationError):
        verify_session_runtime_role(migrator)
    with pytest.raises(AuthConfigurationError):
        verify_session_runtime_role(auth_sync_engine)

    # 2. SD-R08: Direct SELECT/INSERT/UPDATE/DELETE on auth_sessions denied for agentcloud_app & auth_sync.
    for eng in (app_engine, auth_sync_engine):
        with Session(eng) as s:
            with pytest.raises(ProgrammingError):
                s.execute(text("SELECT id FROM public.auth_sessions LIMIT 1"))
            s.rollback()

    # 3. Unauthorized EXECUTE denied for agentcloud_auth_sync.
    with Session(auth_sync_engine) as s:
        with pytest.raises(ProgrammingError):
            s.execute(text("SELECT * FROM public.resolve_active_session('local_test', 'x', 'y')"))
        s.rollback()

    # 4. SD-R09: Partial index & ON DELETE RESTRICT FK exist in PostgreSQL and SQLAlchemy model.
    with Session(migrator) as s:
        idx_def = s.execute(
            text(
                "SELECT indexdef FROM pg_indexes "
                "WHERE schemaname='public' AND tablename='auth_sessions' "
                "AND indexname='ix_auth_sessions_expires_at'"
            )
        ).scalar_one()
        assert "WHERE (status = 'active'::text)" in idx_def
        confdeltype = s.execute(
            text(
                "SELECT confdeltype FROM pg_constraint "
                "WHERE conrelid = 'public.auth_sessions'::regclass AND contype = 'f'"
            )
        ).scalar_one()
        assert confdeltype == "r"  # RESTRICT
        rls_count = s.execute(
            text(
                "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relkind='r' AND c.relrowsecurity AND c.relforcerowsecurity"
            )
        ).scalar_one()
        assert rls_count == 13

    model_idx_names = {idx.name for idx in AuthSession.__table__.indexes}
    assert "ix_auth_sessions_expires_at" in model_idx_names
    assert "ix_auth_sessions_user_status" in model_idx_names
    assert hasattr(User, "session_revoked_after")


@_PG_SKIP
def test_register_idempotent_refresh_no_extension_and_resolve(pg_engines) -> None:
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    auth_time = (datetime.now(UTC) - timedelta(hours=2)).replace(microsecond=0)
    tok1, sid = _mint(
        provider,
        subject=sub,
        email=em,
        session_created_at=auth_time,
        issued_at=datetime.now(UTC).replace(microsecond=0),
    )

    rec1 = asyncio.run(
        register_session_from_access_token(tok1, provider=provider, app_engine=app_engine)
    )
    assert isinstance(rec1, ActiveSessionRecord)
    assert rec1.user_id == uid
    assert rec1.status == "active"
    assert rec1.authenticated_at == auth_time
    assert rec1.expires_at == auth_time + timedelta(days=7)

    # Token refresh: newer iat, same session_id & same session_created_at -> immutable expires_at!
    refreshed_iat = datetime.now(UTC).replace(microsecond=0)
    tok2, _ = _mint(
        provider,
        subject=sub,
        email=em,
        session_id=sid,
        session_created_at=auth_time,
        issued_at=refreshed_iat,
    )
    rec2 = asyncio.run(
        register_session_from_access_token(tok2, provider=provider, app_engine=app_engine)
    )
    assert rec2.session_id == rec1.session_id
    assert rec2.authenticated_at == rec1.authenticated_at
    assert rec2.expires_at == rec1.expires_at

    # Resolve succeeds.
    resolved = asyncio.run(
        resolve_session_from_access_token(tok2, provider=provider, app_engine=app_engine)
    )
    assert resolved.session_id == rec1.session_id


@_PG_SKIP
def test_auth_time_mismatch_and_null_malformed_and_7d_constraint(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    t1 = (datetime.now(UTC) - timedelta(minutes=10)).replace(microsecond=0)
    t2 = (datetime.now(UTC) - timedelta(minutes=5)).replace(microsecond=0)
    now_iat = datetime.now(UTC).replace(microsecond=0)
    tok1, sid = _mint(provider, subject=sub, email=em, session_created_at=t1, issued_at=now_iat)
    asyncio.run(register_session_from_access_token(tok1, provider=provider, app_engine=app_engine))

    # SD-R03: Inconsistent original authenticated_at rejected.
    tok_bad_ts, _ = _mint(provider, subject=sub, email=em, session_id=sid, session_created_at=t2, issued_at=now_iat)
    with pytest.raises(SessionConflictError, match="mismatch"):
        asyncio.run(register_session_from_access_token(tok_bad_ts, provider=provider, app_engine=app_engine))

    # SD-R04 / DI-R06: Exact DataError + SQLSTATE 22023 assertions (no broad Exception catch).
    with Session(app_engine) as s:
        for stmt in (
            "SELECT * FROM public.register_auth_session('local_test', :sub, 'sid-null', now(), NULL)",
            "SELECT * FROM public.register_auth_session('local_test', :sub, 'sid-0', now(), 0)",
            "SELECT * FROM public.register_auth_session('local_test', :sub, 'sid-big', now(), 604801)",
            "SELECT * FROM public.register_auth_session('local_test', :sub, '   ', now(), 3600)",
            "SELECT * FROM public.register_auth_session('local_test', :sub, 'sid-inf', 'infinity'::timestamptz, 3600)",
        ):
            with pytest.raises(DataError) as exc_info:
                s.execute(text(stmt).bindparams(sub=sub))
            sqlstate = getattr(exc_info.value.orig, "sqlstate", None) or getattr(
                exc_info.value.orig, "pgcode", None
            )
            assert sqlstate == "22023"
            s.rollback()

    # SD-02: DB CHECK constraint blocks > 604800s direct insert.
    with Session(migrator) as s:
        with pytest.raises(IntegrityError):
            s.execute(
                text(
                    "INSERT INTO public.auth_sessions "
                    "(user_id, auth_provider, provider_session_id, status, authenticated_at, expires_at) "
                    "VALUES (:uid, 'local_test', 'sid-over-7d', 'active', now(), now() + interval '604801 seconds')"
                ).bindparams(uid=uid)
            )
        s.rollback()


@_PG_SKIP
def test_logout_before_registration_blocks_replay_d_imp01(pg_engines) -> None:
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    _, sub, em = _create_user(auth_sync_engine)
    auth_at = datetime.now(UTC).replace(microsecond=0)
    tok, sid = _mint(provider, subject=sub, email=em, session_created_at=auth_at, issued_at=auth_at)

    # Simulate provider logout failure!
    async def _fail_logout(_token: str, *, scope: str = "local") -> bool:
        raise AuthProviderUnavailableError("supabase down")

    provider.revoke_provider_session = _fail_logout  # type: ignore[method-assign]

    res = asyncio.run(
        logout_session_from_access_token(tok, provider=provider, app_engine=app_engine)
    )
    assert isinstance(res, SessionRevocationResult)
    assert res.provider_session_id == sid
    assert res.outcome == "revoked"
    assert res.local_revoked is True
    assert res.provider_revoked is False

    # Replaying the still-valid JWT MUST fail closed with SessionRevokedError!
    with pytest.raises(SessionRevokedError):
        asyncio.run(register_session_from_access_token(tok, provider=provider, app_engine=app_engine))
    with pytest.raises(SessionRevokedError):
        asyncio.run(resolve_session_from_access_token(tok, provider=provider, app_engine=app_engine))

    # Repeated logout preserves original outcome 'already_revoked'.
    res2 = asyncio.run(
        logout_session_from_access_token(tok, provider=provider, app_engine=app_engine)
    )
    assert res2.outcome == "already_revoked"


@_PG_SKIP
def test_expired_session_logout_and_restrict_delete_sd_r06_sd_r07(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    old_auth = (datetime.now(UTC) - timedelta(days=8)).replace(microsecond=0)
    tok_old, _ = _mint(provider, subject=sub, email=em, session_created_at=old_auth, issued_at=datetime.now(UTC))

    # Expired at registration -> fails closed.
    with pytest.raises(SessionExpiredError):
        asyncio.run(register_session_from_access_token(tok_old, provider=provider, app_engine=app_engine))

    # Insert an active-but-already-elapsed row via migrator to test expired logout transition.
    exp_sid = str(uuid.uuid4())
    tok_exp, _ = _mint(provider, subject=sub, email=em, session_id=exp_sid, session_created_at=old_auth, issued_at=datetime.now(UTC))
    with Session(migrator) as s:
        s.execute(
            text(
                "INSERT INTO public.auth_sessions "
                "(user_id, auth_provider, provider_session_id, status, authenticated_at, expires_at) "
                "VALUES (:uid, 'local_test', :sid, 'active', :a, :e)"
            ).bindparams(uid=uid, sid=exp_sid, a=old_auth, e=old_auth + timedelta(days=7))
        )
        s.commit()

    # SD-R07: Single logout on elapsed session returns 'already_expired' and never sets revoked_at.
    res = asyncio.run(logout_session_from_access_token(tok_exp, provider=provider, app_engine=app_engine))
    assert res.outcome == "already_expired"
    with Session(migrator) as s:
        st, rev_at = s.execute(
            text(
                "SELECT status, revoked_at FROM public.auth_sessions "
                "WHERE auth_provider='local_test' AND provider_session_id=:sid"
            ).bindparams(sid=exp_sid)
        ).one()
        assert st == "expired"
        assert rev_at is None

    # SD-R06: Physical user deletion blocked by ON DELETE RESTRICT while tombstone exists.
    with Session(migrator) as s:
        with pytest.raises(IntegrityError):
            s.execute(text("DELETE FROM public.users WHERE id = :uid").bindparams(uid=uid))
        s.rollback()


@_PG_SKIP
def test_logout_all_cutoff_same_second_and_count_sd_03_sd_04(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    now = datetime.now(UTC).replace(microsecond=0)
    tok1, _ = _mint(provider, subject=sub, email=em, session_created_at=now - timedelta(minutes=5), issued_at=now)
    tok2, _ = _mint(provider, subject=sub, email=em, session_created_at=now, issued_at=now)
    asyncio.run(register_session_from_access_token(tok1, provider=provider, app_engine=app_engine))
    asyncio.run(register_session_from_access_token(tok2, provider=provider, app_engine=app_engine))

    # Add 1 elapsed active row — must NOT be counted as newly revoked!
    with Session(migrator) as s:
        old = now - timedelta(days=8)
        s.execute(
            text(
                "INSERT INTO public.auth_sessions "
                "(user_id, auth_provider, provider_session_id, status, authenticated_at, expires_at) "
                "VALUES (:uid, 'local_test', :sid, 'active', :a, :e)"
            ).bindparams(uid=uid, sid=str(uuid.uuid4()), a=old, e=old + timedelta(days=7))
        )
        s.commit()

    out = asyncio.run(logout_all_sessions_from_access_token(tok2, provider=provider, app_engine=app_engine))
    assert isinstance(out, LogoutAllResult)
    assert out.revoked_active_count == 2
    assert out.local_revoked is True

    # New session created in the SAME integer second (<= fractional clock_timestamp cutoff) fails closed (D-IMP03)!
    tok_same_sec, _ = _mint(provider, subject=sub, email=em, session_created_at=now, issued_at=now)
    with pytest.raises(SessionRevokedError):
        asyncio.run(register_session_from_access_token(tok_same_sec, provider=provider, app_engine=app_engine))

    # E-02: Replaying logout-all with the now-revoked initiating token MUST fail closed!
    with pytest.raises(SessionRevokedError):
        asyncio.run(logout_all_sessions_from_access_token(tok2, provider=provider, app_engine=app_engine))

    # A brand-new post-cutoff session can perform logout-all (monotonic cutoff, 0 others active).
    # FC-E03: Derive post_cutoff deterministically from the persisted DB cutoff c1 rather than
    # `now + 1s`, eliminating wall-clock second-rollover flakiness against clock_timestamp().
    with Session(migrator) as s:
        c1 = s.execute(text("SELECT session_revoked_after FROM public.users WHERE id=:uid").bindparams(uid=uid)).scalar_one()
    post_cutoff = c1.replace(microsecond=0) + timedelta(seconds=1)
    tok_new, _ = _mint(
        provider,
        subject=sub,
        email=em,
        session_created_at=post_cutoff,
        issued_at=post_cutoff,
    )
    asyncio.run(register_session_from_access_token(tok_new, provider=provider, app_engine=app_engine))
    out2 = asyncio.run(logout_all_sessions_from_access_token(tok_new, provider=provider, app_engine=app_engine))
    assert out2.revoked_active_count == 1
    with Session(migrator) as s:
        c2 = s.execute(text("SELECT session_revoked_after FROM public.users WHERE id=:uid").bindparams(uid=uid)).scalar_one()
    assert c2 >= c1


@_PG_SKIP
def test_concurrent_cross_user_collision_and_same_session_role_check(pg_engines) -> None:
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    _, sub_a, em_a = _create_user(auth_sync_engine)
    _, sub_b, em_b = _create_user(auth_sync_engine)
    shared_sid = str(uuid.uuid4())
    now = datetime.now(UTC).replace(microsecond=0)
    tok_a, _ = _mint(provider, subject=sub_a, email=em_a, session_id=shared_sid, session_created_at=now, issued_at=now)
    tok_b, _ = _mint(provider, subject=sub_b, email=em_b, session_id=shared_sid, session_created_at=now, issued_at=now)

    def _reg(tok: str) -> str:
        try:
            asyncio.run(register_session_from_access_token(tok, provider=provider, app_engine=app_engine))
            return "ok"
        except SessionConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(_reg, [tok_a, tok_b]))
    assert outcomes == ["conflict", "ok"]

    # Verify same-connection role check & register_auth_session share exact DBAPI connection.
    observed: list[tuple[int, str]] = []

    def _capture(conn, cursor, statement, parameters, context, executemany):
        stmt = " ".join(statement.split())
        if "pg_roles" in stmt or "register_auth_session" in stmt:
            observed.append((id(conn.connection.dbapi_connection), stmt))

    event.listen(app_engine, "before_cursor_execute", _capture)
    try:
        tok_c, _ = _mint(provider, subject=sub_a, email=em_a, session_created_at=now, issued_at=now)
        asyncio.run(register_session_from_access_token(tok_c, provider=provider, app_engine=app_engine))
    finally:
        event.remove(app_engine, "before_cursor_execute", _capture)
    assert len(observed) == 2
    assert observed[0][0] == observed[1][0]


@_PG_SKIP
def test_disabled_and_unverified_users_blocked_d_imp05(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    now = datetime.now(UTC).replace(microsecond=0)
    tok, _ = _mint(provider, subject=sub, email=em, session_created_at=now, issued_at=now)
    asyncio.run(register_session_from_access_token(tok, provider=provider, app_engine=app_engine))

    with Session(migrator) as s:
        s.execute(text("UPDATE public.users SET status='suspended' WHERE id=:uid").bindparams(uid=uid))
        s.commit()

    with pytest.raises(AccountDisabledError):
        asyncio.run(resolve_session_from_access_token(tok, provider=provider, app_engine=app_engine))
    with pytest.raises(AccountDisabledError):
        asyncio.run(register_session_from_access_token(tok, provider=provider, app_engine=app_engine))

    _, sub_u, em_u = _create_user(auth_sync_engine, email_verified=False)
    tok_u, _ = _mint(provider, subject=sub_u, email=em_u, email_confirmed=False, session_created_at=now, issued_at=now)
    with pytest.raises(EmailNotVerifiedError):
        asyncio.run(register_session_from_access_token(tok_u, provider=provider, app_engine=app_engine))


def test_db_error_classification_di_r05() -> None:
    class _FakeOrig(Exception):
        def __init__(self, sqlstate: str, msg: str):
            super().__init__(msg)
            self.sqlstate = sqlstate

    def _err(sqlstate: str, msg: str, cls=DBAPIError) -> DBAPIError:
        return cls("stmt", {}, _FakeOrig(sqlstate, msg))

    assert isinstance(_translate_db_error(_err("42501", "USER_NOT_ACTIVE")), AccountDisabledError)
    assert isinstance(_translate_db_error(_err("42501", "permission denied")), AuthConfigurationError)
    assert isinstance(_translate_db_error(_err("P0002", "USER_NOT_FOUND")), InvalidTokenError)
    assert isinstance(_translate_db_error(_err("23505", "SESSION_OWNERSHIP_CONFLICT")), SessionConflictError)
    assert isinstance(_translate_db_error(_err("22023", "SESSION_AUTH_TIME_MISMATCH")), SessionConflictError)
    assert isinstance(_translate_db_error(_err("22023", "INVALID_PROVIDER_SESSION_ID")), InvalidTokenError)
    assert isinstance(_translate_db_error(_err("40001", "serialization failure")), SessionRetryableError)
    assert isinstance(_translate_db_error(_err("40P01", "deadlock detected")), SessionRetryableError)
    assert isinstance(
        _translate_db_error(_err("08006", "connection failure", OperationalError)),
        AuthProviderUnavailableError,
    )
    assert isinstance(_translate_db_error(_err("XX000", "internal error")), AuthConfigurationError)


@_PG_SKIP
def test_resolve_and_logout_validate_session_created_at_di_r01_di_r02(pg_engines) -> None:
    _, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    _, sub, em = _create_user(auth_sync_engine)
    t1 = (datetime.now(UTC) - timedelta(minutes=10)).replace(microsecond=0)
    t2 = (datetime.now(UTC) - timedelta(minutes=4)).replace(microsecond=0)
    now_iat = datetime.now(UTC).replace(microsecond=0)
    tok_valid, sid = _mint(provider, subject=sub, email=em, session_created_at=t1, issued_at=now_iat)
    asyncio.run(register_session_from_access_token(tok_valid, provider=provider, app_engine=app_engine))

    # DI-R01: resolve rejects missing or mismatched session_created_at.
    tok_missing, _ = _mint(
        provider, subject=sub, email=em, session_id=sid, omit_session_created_at=True, issued_at=now_iat
    )
    with pytest.raises(InvalidTokenError, match="session_created_at"):
        asyncio.run(resolve_session_from_access_token(tok_missing, provider=provider, app_engine=app_engine))

    tok_mismatch, _ = _mint(
        provider, subject=sub, email=em, session_id=sid, session_created_at=t2, issued_at=now_iat
    )
    with pytest.raises(SessionConflictError, match="mismatch"):
        asyncio.run(resolve_session_from_access_token(tok_mismatch, provider=provider, app_engine=app_engine))

    # DI-R02: logout rejects missing session_created_at before any DB write.
    tok_pre_missing, sid_pre = _mint(
        provider, subject=sub, email=em, omit_session_created_at=True, issued_at=now_iat
    )
    with pytest.raises(InvalidTokenError, match="session_created_at"):
        asyncio.run(logout_session_from_access_token(tok_pre_missing, provider=provider, app_engine=app_engine))


@_PG_SKIP
def test_register_requires_synced_local_user_di_r03(pg_engines) -> None:
    _, app_engine, _ = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    unseen_sub = str(uuid.uuid4())
    tok, _ = _mint(provider, subject=unseen_sub, email=f"unseen-{uuid.uuid4().hex[:6]}@example.test")
    with pytest.raises(InvalidTokenError, match="not found"):
        asyncio.run(register_session_from_access_token(tok, provider=provider, app_engine=app_engine))


@_PG_SKIP
def test_deterministic_concurrency_and_lock_wait_cutoff_di_r04(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    now = datetime.now(UTC).replace(microsecond=0)

    # 1. Concurrent repeated registration for same user/session -> single session_id.
    sid_same = str(uuid.uuid4())
    tok_same, _ = _mint(provider, subject=sub, email=em, session_id=sid_same, session_created_at=now, issued_at=now)
    barrier1 = threading.Barrier(2)

    def _reg_same(_: int) -> uuid.UUID:
        barrier1.wait()
        return asyncio.run(
            register_session_from_access_token(tok_same, provider=provider, app_engine=app_engine)
        ).session_id

    with ThreadPoolExecutor(max_workers=2) as pool:
        sids = list(pool.map(_reg_same, range(2)))
    assert sids[0] == sids[1]

    # 2. Concurrent registration vs single-session logout -> after both finish, session MUST be revoked.
    sid_race = str(uuid.uuid4())
    tok_race, _ = _mint(provider, subject=sub, email=em, session_id=sid_race, session_created_at=now, issued_at=now)
    barrier2 = threading.Barrier(2)

    def _race_reg() -> str:
        barrier2.wait()
        try:
            asyncio.run(register_session_from_access_token(tok_race, provider=provider, app_engine=app_engine))
            return "registered"
        except SessionRevokedError:
            return "revoked"

    def _race_logout() -> str:
        barrier2.wait()
        return asyncio.run(logout_session_from_access_token(tok_race, provider=provider, app_engine=app_engine)).outcome

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_reg = pool.submit(_race_reg)
        f_log = pool.submit(_race_logout)
        f_reg.result()
        assert f_log.result() in ("revoked", "already_revoked")

    with pytest.raises(SessionRevokedError):
        asyncio.run(resolve_session_from_access_token(tok_race, provider=provider, app_engine=app_engine))
    with pytest.raises(SessionRevokedError):
        asyncio.run(register_session_from_access_token(tok_race, provider=provider, app_engine=app_engine))

    # 3. Logout-all waiting on user-row lock MUST capture post-lock clock_timestamp() (SD-R02 / DI-R04 / E-02).
    tok_la, _ = _mint(provider, subject=sub, email=em, session_created_at=now, issued_at=now)
    asyncio.run(register_session_from_access_token(tok_la, provider=provider, app_engine=app_engine))
    lock_conn = migrator.connect()
    tx = lock_conn.begin()
    try:
        lock_conn.execute(text("SELECT id FROM public.users WHERE id = :uid FOR UPDATE").bindparams(uid=uid))
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                lambda: asyncio.run(
                    logout_all_sessions_from_access_token(tok_la, provider=provider, app_engine=app_engine)
                )
            )
            time.sleep(0.15)
            release_time = datetime.now(UTC)
            tx.commit()
            future.result()
    finally:
        lock_conn.close()

    with Session(migrator) as s:
        cutoff = s.execute(
            text("SELECT session_revoked_after FROM public.users WHERE id = :uid").bindparams(uid=uid)
        ).scalar_one()
    assert cutoff >= release_time - timedelta(milliseconds=50)


@_PG_SKIP
def test_revoke_auth_session_single_overload_and_grants_di_r08(pg_engines) -> None:
    migrator, _, _ = pg_engines
    with Session(migrator) as s:
        rows = s.execute(
            text(
                """
                SELECT pg_catalog.pg_get_function_identity_arguments(p.oid) AS args,
                       pg_catalog.pg_get_userbyid(p.proowner) AS owner,
                       pg_catalog.has_function_privilege('public', p.oid, 'EXECUTE') AS pub_exec,
                       pg_catalog.has_function_privilege('agentcloud_auth_sync', p.oid, 'EXECUTE') AS sync_exec,
                       pg_catalog.has_function_privilege('agentcloud_app', p.oid, 'EXECUTE') AS app_exec
                FROM pg_catalog.pg_proc AS p
                JOIN pg_catalog.pg_namespace AS n ON n.oid = p.pronamespace
                WHERE n.nspname = 'public' AND p.proname = 'revoke_auth_session'
                """
            )
        ).all()
    assert len(rows) == 1
    args, owner, pub_exec, sync_exec, app_exec = rows[0]
    assert args == "p_auth_provider text, p_provider_subject text, p_provider_session_id text, p_reason text, p_authenticated_at timestamp with time zone"
    assert owner == "agentcloud_security_definer"
    assert pub_exec is False
    assert sync_exec is False
    assert app_exec is True


@_PG_SKIP
def test_fa_d01_reg_vs_logout_all_resolve_vs_revocation_and_expiry_vs_revocation(pg_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_engines
    provider = LocalTestAuthProvider(environment="test")
    uid, sub, em = _create_user(auth_sync_engine)
    now = datetime.now(UTC).replace(microsecond=0)

    # 1. Registration vs logout-all (Barrier): initiate logout-all with an active session!
    tok_active_la, _ = _mint(provider, subject=sub, email=em, session_created_at=now, issued_at=now)
    asyncio.run(register_session_from_access_token(tok_active_la, provider=provider, app_engine=app_engine))
    tok_reg_la, _ = _mint(provider, subject=sub, email=em, session_created_at=now, issued_at=now)
    barrier = threading.Barrier(2)

    def _reg() -> str:
        barrier.wait()
        try:
            asyncio.run(register_session_from_access_token(tok_reg_la, provider=provider, app_engine=app_engine))
            return "registered"
        except SessionRevokedError:
            return "revoked"

    def _logout_all() -> int:
        barrier.wait()
        return asyncio.run(
            logout_all_sessions_from_access_token(tok_active_la, provider=provider, app_engine=app_engine)
        ).revoked_active_count

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_reg = pool.submit(_reg)
        f_la = pool.submit(_logout_all)
        f_reg.result()
        f_la.result()

    with pytest.raises(SessionRevokedError):
        asyncio.run(resolve_session_from_access_token(tok_reg_la, provider=provider, app_engine=app_engine))

    # 2. Resolution vs committed revocation: new post-cutoff session registered, revoked, then resolved -> fails closed.
    time.sleep(0.05)
    after_ts = datetime.now(UTC).replace(microsecond=0) + timedelta(seconds=1)
    # Wait briefly if needed so after_ts is strictly > cutoff without exceeding +30s future skew.
    tok_res, _ = _mint(provider, subject=sub, email=em, session_created_at=after_ts, issued_at=after_ts)
    asyncio.run(register_session_from_access_token(tok_res, provider=provider, app_engine=app_engine))
    assert asyncio.run(resolve_session_from_access_token(tok_res, provider=provider, app_engine=app_engine)).status == "active"

    rev_out = asyncio.run(logout_session_from_access_token(tok_res, provider=provider, app_engine=app_engine))
    assert rev_out.outcome == "revoked"
    assert rev_out.local_revoked is True
    with pytest.raises(SessionRevokedError):
        asyncio.run(resolve_session_from_access_token(tok_res, provider=provider, app_engine=app_engine))

    # 3. Expiry vs revocation race (concurrent single logout vs logout-all on elapsed active session).
    old = now - timedelta(days=8)
    exp_sid = str(uuid.uuid4())
    tok_exp, _ = _mint(provider, subject=sub, email=em, session_id=exp_sid, session_created_at=old, issued_at=now)
    with Session(migrator) as s:
        s.execute(
            text(
                "INSERT INTO public.auth_sessions "
                "(user_id, auth_provider, provider_session_id, status, authenticated_at, expires_at) "
                "VALUES (:uid, 'local_test', :sid, 'active', :a, :e)"
            ).bindparams(uid=uid, sid=exp_sid, a=old, e=old + timedelta(days=7))
        )
        s.commit()

    barrier_exp = threading.Barrier(2)

    def _single_logout() -> str:
        barrier_exp.wait()
        return asyncio.run(logout_session_from_access_token(tok_exp, provider=provider, app_engine=app_engine)).outcome

    def _all_logout_expired() -> str:
        barrier_exp.wait()
        try:
            asyncio.run(logout_all_sessions_from_access_token(tok_exp, provider=provider, app_engine=app_engine))
            return "unexpected_ok"
        except SessionExpiredError:
            return "expired"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_single_logout)
        f2 = pool.submit(_all_logout_expired)
        assert f1.result() == "already_expired"
        assert f2.result() == "expired"

    with Session(migrator) as s:
        st, rev_at = s.execute(
            text(
                "SELECT status, revoked_at FROM public.auth_sessions "
                "WHERE auth_provider='local_test' AND provider_session_id=:sid"
            ).bindparams(sid=exp_sid)
        ).one()
        assert st == "expired"
        assert rev_at is None
