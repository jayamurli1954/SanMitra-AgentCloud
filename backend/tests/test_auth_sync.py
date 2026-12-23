import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.auth.local_test_provider import LocalTestAuthProvider
from app.auth.provider import (
    AuthConfigurationError,
    AuthProviderUnavailableError,
    InvalidTokenError,
    VerifiedClaims,
    VerifiedUserState,
)
from app.auth.sync import (
    EMAIL_UNIQUE_CONSTRAINT,
    AccountDisabledError,
    EmailNotVerifiedError,
    IdentityConflictError,
    IdentitySyncError,
    RegistrationSyncResult,
    SyncedIdentity,
    _is_authoritatively_verified,
    _is_email_unique_violation,
    auth_error_to_http_exception,
    create_auth_sync_engine,
    ensure_active_verified_identity,
    fetch_synced_identity,
    sync_identity_from_access_token,
    sync_pending_registration_state,
    upsert_verified_identity,
    verify_auth_sync_role,
)
from app.core.config import get_settings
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

_PG_INTEGRATION_SKIP = pytest.mark.skipif(
    not MIGRATOR_URL or not APP_URL or not AUTH_SYNC_URL,
    reason="POSTGRES_TEST_MIGRATOR_URL, POSTGRES_TEST_APP_URL, and POSTGRES_TEST_AUTH_SYNC_URL are not configured",
)


def _sample_identity(*, status: str = "active", email_verified: bool = True) -> SyncedIdentity:
    now = datetime.now(timezone.utc)
    return SyncedIdentity(
        user_id=uuid.uuid4(),
        provider="local_test",
        subject=str(uuid.uuid4()),
        email="user@example.test",
        full_name="Test User",
        status=status,
        email_verified=email_verified,
        created_at=now,
        updated_at=now,
    )


def _sample_claims(*, provider: str = "local_test", subject: str = "sub-1") -> VerifiedClaims:
    now = datetime.now(timezone.utc)
    return VerifiedClaims(
        provider=provider,
        subject=subject,
        session_id=str(uuid.uuid4()),
        email="user@example.test",
        email_verified=True,
        full_name="Test User",
        issued_at=now,
        expires_at=now + timedelta(seconds=300),
        session_created_at=now,
        algorithm="ES256",
    )


def _sample_user_state(
    *,
    provider: str = "local_test",
    subject: str = "sub-1",
    email: str = "user@example.test",
    email_confirmed: bool = True,
    email_confirmed_at: datetime | None = datetime.now(timezone.utc),
    full_name: str | None = "Test User",
) -> VerifiedUserState:
    return VerifiedUserState(
        provider=provider,
        subject=subject,
        email=email,
        email_confirmed=email_confirmed,
        email_confirmed_at=email_confirmed_at,
        full_name=full_name,
        last_sign_in_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# Pure unit tests (no DB required)
# ---------------------------------------------------------------------------


def test_authoritative_verification_requires_timestamp() -> None:
    now = datetime.now(timezone.utc)
    assert _is_authoritatively_verified(
        _sample_user_state(email_confirmed=True, email_confirmed_at=now)
    ) is True
    assert _is_authoritatively_verified(
        _sample_user_state(email_confirmed=True, email_confirmed_at=None)
    ) is False
    assert _is_authoritatively_verified(
        _sample_user_state(email_confirmed=False, email_confirmed_at=now)
    ) is False
    assert _is_authoritatively_verified(
        _sample_user_state(email_confirmed=False, email_confirmed_at=None)
    ) is False


def test_ensure_active_verified_identity_gates() -> None:
    active = _sample_identity(status="active", email_verified=True)
    assert ensure_active_verified_identity(active) == active

    with pytest.raises(AccountDisabledError):
        ensure_active_verified_identity(_sample_identity(status="suspended", email_verified=True))

    with pytest.raises(AccountDisabledError):
        ensure_active_verified_identity(_sample_identity(status="deleted", email_verified=True))

    with pytest.raises(EmailNotVerifiedError):
        ensure_active_verified_identity(
            _sample_identity(status="pending_verification", email_verified=False)
        )

    with pytest.raises(EmailNotVerifiedError):
        ensure_active_verified_identity(_sample_identity(status="active", email_verified=False))


def test_auth_error_http_mapping_is_safe() -> None:
    cases = [
        (InvalidTokenError("bad jwt details"), 401, "Invalid or expired credentials."),
        (AccountDisabledError("row status=deleted"), 403, "Account is not active."),
        (EmailNotVerifiedError("pending"), 403, "Email address is not verified."),
        (IdentityConflictError("duplicate email alice@x"), 409, "Account identity conflict."),
        (AuthProviderUnavailableError("timeout"), 503, "Authentication provider unavailable."),
        (IdentitySyncError("sql detail"), 500, "Authentication service error."),
        (AuthConfigurationError("missing env"), 500, "Authentication service error."),
    ]
    for err, expected_status, expected_detail in cases:
        http_exc = auth_error_to_http_exception(err)
        assert http_exc.status_code == expected_status
        assert http_exc.detail == expected_detail


def test_email_unique_violation_detection() -> None:
    class _Diag:
        def __init__(self, constraint_name: str):
            self.constraint_name = constraint_name

    class _Orig(Exception):
        def __init__(self, sqlstate: str, constraint_name: str):
            super().__init__(f"duplicate key value violates unique constraint {constraint_name!r}")
            self.sqlstate = sqlstate
            self.diag = _Diag(constraint_name)

    email_err = IntegrityError("stmt", {}, _Orig("23505", EMAIL_UNIQUE_CONSTRAINT))
    other_err = IntegrityError("stmt", {}, _Orig("23505", "uq_users_provider_subject"))
    non_unique_err = IntegrityError("stmt", {}, _Orig("23502", EMAIL_UNIQUE_CONSTRAINT))

    assert _is_email_unique_violation(email_err) is True
    assert _is_email_unique_violation(other_err) is False
    assert _is_email_unique_violation(non_unique_err) is False


def test_upsert_verified_identity_rejects_subject_or_provider_mismatch() -> None:
    dummy_engine = create_engine("sqlite:///:memory:")
    try:
        with pytest.raises(InvalidTokenError):
            upsert_verified_identity(
                dummy_engine,
                claims=_sample_claims(provider="supabase", subject="sub-1"),
                user_state=_sample_user_state(provider="local_test", subject="sub-1"),
            )
        with pytest.raises(InvalidTokenError):
            upsert_verified_identity(
                dummy_engine,
                claims=_sample_claims(provider="local_test", subject="sub-1"),
                user_state=_sample_user_state(provider="local_test", subject="sub-2"),
            )
    finally:
        dummy_engine.dispose()


def test_upsert_verified_identity_rejects_missing_attributes() -> None:
    dummy_engine = create_engine("sqlite:///:memory:")
    try:
        with pytest.raises(IdentitySyncError):
            upsert_verified_identity(
                dummy_engine,
                claims=_sample_claims(),
                user_state=_sample_user_state(email="   "),
            )
        with pytest.raises(IdentitySyncError):
            upsert_verified_identity(
                dummy_engine,
                claims=_sample_claims(subject=""),
                user_state=_sample_user_state(subject=""),
            )
        with pytest.raises(IdentitySyncError):
            upsert_verified_identity(
                dummy_engine,
                claims=_sample_claims(provider=""),
                user_state=_sample_user_state(provider=""),
            )
    finally:
        dummy_engine.dispose()


def test_upsert_verified_identity_requires_verified_claims_ic01() -> None:
    dummy_engine = create_engine("sqlite:///:memory:")
    try:
        with pytest.raises(TypeError):
            upsert_verified_identity(  # type: ignore[call-arg]
                dummy_engine,
                user_state=_sample_user_state(),
            )
        with pytest.raises(InvalidTokenError):
            upsert_verified_identity(
                dummy_engine,
                claims=None,  # type: ignore[arg-type]
                user_state=_sample_user_state(),
            )
        with pytest.raises(InvalidTokenError):
            upsert_verified_identity(
                dummy_engine,
                claims=_sample_claims(),
                user_state=None,  # type: ignore[arg-type]
            )
    finally:
        dummy_engine.dispose()


def test_sync_identity_has_no_require_active_bypass_ic02() -> None:
    import inspect

    sig = inspect.signature(sync_identity_from_access_token)
    assert "require_active" not in sig.parameters


def test_create_auth_sync_engine_rejects_sqlite_in_production() -> None:
    with pytest.raises(ValueError, match="SQLite"):
        create_auth_sync_engine("sqlite:///:memory:", environment="production")


def test_settings_reads_auth_sync_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_SYNC_DATABASE_URL", "postgresql+psycopg://u:p@localhost:5432/agentcloud_test")
    assert (
        get_settings().auth_sync_database_url
        == "postgresql+psycopg://u:p@localhost:5432/agentcloud_test"
    )


def test_no_auth_routes_mounted_in_phase_3b2c() -> None:
    auth_paths = {path for path in app.openapi()["paths"] if path.startswith("/api/v1/auth")}
    assert auth_paths == {
        "/api/v1/auth/session",
        "/api/v1/auth/me",
        "/api/v1/auth/logout",
        "/api/v1/auth/logout-all",
    }


# ---------------------------------------------------------------------------
# PostgreSQL 16 integration tests (agentcloud_test only)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_sync_engines():
    migrator = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    app_engine = create_engine(APP_URL, pool_size=1, max_overflow=0, pool_pre_ping=True)
    auth_sync_engine = create_auth_sync_engine(AUTH_SYNC_URL, environment="test")
    try:
        yield migrator, app_engine, auth_sync_engine
    finally:
        auth_sync_engine.dispose()
        app_engine.dispose()
        migrator.dispose()


def _unique_email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.test"


@_PG_INTEGRATION_SKIP
def test_sync_verified_identity_end_to_end(pg_sync_engines) -> None:
    _, app_engine, auth_sync_engine = pg_sync_engines
    provider = LocalTestAuthProvider(environment="test")
    email = _unique_email("sync-ok")
    subject = str(uuid.uuid4())
    token = provider.mint_test_token(
        subject=subject,
        email=email,
        email_confirmed=True,
        full_name="Verified User",
    )

    identity = asyncio.run(
        sync_identity_from_access_token(
            token,
            provider=provider,
            auth_sync_engine=auth_sync_engine,
            app_engine=app_engine,
        )
    )
    assert identity.provider == "local_test"
    assert identity.subject == subject
    assert identity.email == email.lower()
    assert identity.full_name == "Verified User"
    assert identity.status == "active"
    assert identity.email_verified is True

    # Re-sync updates email cleanly on same user_id.
    new_email = _unique_email("sync-updated")
    token2 = provider.mint_test_token(
        subject=subject,
        email=new_email,
        email_confirmed=True,
        full_name="Updated Name",
    )
    identity2 = asyncio.run(
        sync_identity_from_access_token(
            token2,
            provider=provider,
            auth_sync_engine=auth_sync_engine,
            app_engine=app_engine,
        )
    )
    assert identity2.user_id == identity.user_id
    assert identity2.email == new_email.lower()
    assert identity2.full_name == "Updated Name"


@_PG_INTEGRATION_SKIP
def test_sync_unverified_identity_fails_closed(pg_sync_engines) -> None:
    _, app_engine, auth_sync_engine = pg_sync_engines
    provider = LocalTestAuthProvider(environment="test")
    email = _unique_email("sync-unverified")
    subject = str(uuid.uuid4())
    token = provider.mint_test_token(
        subject=subject,
        email=email,
        email_confirmed=False,
        full_name="Unverified User",
    )

    with pytest.raises(EmailNotVerifiedError):
        asyncio.run(
            sync_identity_from_access_token(
                token,
                provider=provider,
                auth_sync_engine=auth_sync_engine,
                app_engine=app_engine,
            )
        )

    pending = asyncio.run(
        sync_pending_registration_state(
            token,
            provider=provider,
            auth_sync_engine=auth_sync_engine,
            app_engine=app_engine,
        )
    )
    assert isinstance(pending, RegistrationSyncResult)
    assert pending.status == "pending_verification"
    assert pending.email_verified is False


@_PG_INTEGRATION_SKIP
def test_sync_email_collision_returns_conflict_without_merge(pg_sync_engines) -> None:
    _, app_engine, auth_sync_engine = pg_sync_engines
    provider = LocalTestAuthProvider(environment="test")
    shared_email = _unique_email("collision")
    subj_a = str(uuid.uuid4())
    subj_b = str(uuid.uuid4())

    token_a = provider.mint_test_token(subject=subj_a, email=shared_email, email_confirmed=True)
    user_a = asyncio.run(
        sync_identity_from_access_token(
            token_a,
            provider=provider,
            auth_sync_engine=auth_sync_engine,
            app_engine=app_engine,
        )
    )

    token_b = provider.mint_test_token(
        subject=subj_b,
        email=shared_email.upper(),
        email_confirmed=True,
    )
    with pytest.raises(IdentityConflictError) as exc_info:
        asyncio.run(
            sync_identity_from_access_token(
                token_b,
                provider=provider,
                auth_sync_engine=auth_sync_engine,
                app_engine=app_engine,
            )
        )
    assert auth_error_to_http_exception(exc_info.value).status_code == 409

    # Original owner remains intact and unchanged.
    reloaded = fetch_synced_identity(app_engine, user_id=user_a.user_id)
    assert reloaded.subject == subj_a
    assert reloaded.email == shared_email.lower()


@_PG_INTEGRATION_SKIP
@pytest.mark.parametrize("disabled_status", ["suspended", "deleted"])
def test_sync_preserves_disabled_status_and_blocks_access(
    pg_sync_engines, disabled_status: str
) -> None:
    migrator, app_engine, auth_sync_engine = pg_sync_engines
    provider = LocalTestAuthProvider(environment="test")
    email = _unique_email(f"disabled-{disabled_status}")
    subject = str(uuid.uuid4())
    token = provider.mint_test_token(subject=subject, email=email, email_confirmed=True)

    user = asyncio.run(
        sync_identity_from_access_token(
            token,
            provider=provider,
            auth_sync_engine=auth_sync_engine,
            app_engine=app_engine,
        )
    )

    with Session(migrator) as session:
        session.execute(
            text("UPDATE public.users SET status = :status WHERE id = :id"),
            {"status": disabled_status, "id": user.user_id},
        )
        session.commit()

    with pytest.raises(AccountDisabledError) as exc_info:
        asyncio.run(
            sync_identity_from_access_token(
                token,
                provider=provider,
                auth_sync_engine=auth_sync_engine,
                app_engine=app_engine,
            )
        )
    assert auth_error_to_http_exception(exc_info.value).status_code == 403

    # Pending registration helper must ALSO reject suspended/deleted accounts (IC-02 / SR-07).
    with pytest.raises(AccountDisabledError):
        asyncio.run(
            sync_pending_registration_state(
                token,
                provider=provider,
                auth_sync_engine=auth_sync_engine,
                app_engine=app_engine,
            )
        )

    reloaded = fetch_synced_identity(app_engine, user_id=user.user_id)
    assert reloaded.status == disabled_status


@_PG_INTEGRATION_SKIP
def test_auth_sync_role_cannot_select_users_directly(pg_sync_engines) -> None:
    _, _, auth_sync_engine = pg_sync_engines
    with Session(auth_sync_engine) as session:
        with pytest.raises(ProgrammingError):
            session.execute(text("SELECT id FROM public.users LIMIT 1"))
        session.rollback()


def test_sync_provider_failure_propagates_safely() -> None:
    class _FailingProvider:
        async def verify_access_token(self, token: str):
            return _sample_claims()

        async def fetch_verified_user_state(self, access_token: str):
            raise AuthProviderUnavailableError("upstream timeout detail")

        async def revoke_provider_session(self, access_token: str, *, scope: str = "local") -> bool:
            return False

        async def aclose(self) -> None:
            return None

    dummy_engine = create_engine("sqlite:///:memory:")
    try:
        with pytest.raises(AuthProviderUnavailableError) as exc_info:
            asyncio.run(
                sync_identity_from_access_token(
                    "tok",
                    provider=_FailingProvider(),
                    auth_sync_engine=dummy_engine,
                    app_engine=dummy_engine,
                )
            )
        http_exc = auth_error_to_http_exception(exc_info.value)
        assert http_exc.status_code == 503
        assert http_exc.detail == "Authentication provider unavailable."
    finally:
        dummy_engine.dispose()


def test_sync_database_transaction_failure_fails_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy.exc import OperationalError

    dummy_engine = create_engine("sqlite:///:memory:")
    try:
        # Unverifiable role fails closed with AuthConfigurationError (IC-04).
        with pytest.raises(AuthConfigurationError) as cfg_exc:
            upsert_verified_identity(
                dummy_engine,
                claims=_sample_claims(),
                user_state=_sample_user_state(),
            )
        assert auth_error_to_http_exception(cfg_exc.value).status_code == 500

        # When role verification succeeds, DBAPIError during upsert returns safe IdentitySyncError.
        monkeypatch.setattr("app.auth.sync._verify_auth_sync_role_on_session", lambda _sess: None)
        with pytest.raises(IdentitySyncError) as exc_info:
            upsert_verified_identity(
                dummy_engine,
                claims=_sample_claims(),
                user_state=_sample_user_state(),
            )
        http_exc = auth_error_to_http_exception(exc_info.value)
        assert http_exc.status_code == 500
        assert http_exc.detail == "Authentication service error."
    finally:
        dummy_engine.dispose()


def test_public_auth_exports_exclude_low_level_sync_helpers_fc_c02() -> None:
    import app.auth as auth_pkg

    assert "upsert_verified_identity" not in auth_pkg.__all__
    assert "fetch_synced_identity" not in auth_pkg.__all__
    assert "select_upsert_identity_user" not in auth_pkg.__all__
    assert "sync_identity_from_access_token" in auth_pkg.__all__
    assert "sync_pending_registration_state" in auth_pkg.__all__


@_PG_INTEGRATION_SKIP
def test_role_check_and_upsert_share_same_connection_fc_c01(pg_sync_engines) -> None:
    from sqlalchemy import event

    _, _, auth_sync_engine = pg_sync_engines
    observed: list[tuple[int, str]] = []

    def _capture(conn, cursor, statement, parameters, context, executemany):
        stmt = " ".join(statement.split())
        if "pg_roles" in stmt or "upsert_identity_user" in stmt:
            observed.append((id(conn.connection.dbapi_connection), stmt))

    event.listen(auth_sync_engine, "before_cursor_execute", _capture)
    try:
        provider = LocalTestAuthProvider(environment="test")
        subject = str(uuid.uuid4())
        email = _unique_email("same-conn")
        token = provider.mint_test_token(subject=subject, email=email, email_confirmed=True)
        claims = asyncio.run(provider.verify_access_token(token))
        user_state = asyncio.run(provider.fetch_verified_user_state(token))
        upsert_verified_identity(auth_sync_engine, user_state=user_state, claims=claims)
    finally:
        event.remove(auth_sync_engine, "before_cursor_execute", _capture)

    assert len(observed) == 2
    assert "pg_roles" in observed[0][1]
    assert "upsert_identity_user" in observed[1][1]
    assert observed[0][0] == observed[1][0], "role verification and upsert must share the same DB connection"


@_PG_INTEGRATION_SKIP
def test_verify_auth_sync_role_rejects_wrong_or_privileged_roles_ic04(pg_sync_engines) -> None:
    migrator, app_engine, auth_sync_engine = pg_sync_engines
    # Correct restricted role passes.
    verify_auth_sync_role(auth_sync_engine)

    # Privileged migrator and runtime app roles MUST fail closed.
    with pytest.raises(AuthConfigurationError):
        verify_auth_sync_role(migrator)

    with pytest.raises(AuthConfigurationError):
        verify_auth_sync_role(app_engine)


@_PG_INTEGRATION_SKIP
def test_concurrent_identity_sync_is_idempotent(pg_sync_engines) -> None:
    _, app_engine, auth_sync_engine = pg_sync_engines
    provider = LocalTestAuthProvider(environment="test")
    email = _unique_email("concurrent-same")
    subject = str(uuid.uuid4())
    token = provider.mint_test_token(subject=subject, email=email, email_confirmed=True)

    def _run_sync(_: int) -> uuid.UUID:
        return asyncio.run(
            sync_identity_from_access_token(
                token,
                provider=provider,
                auth_sync_engine=auth_sync_engine,
                app_engine=app_engine,
            )
        ).user_id

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_run_sync, range(2)))

    assert results[0] == results[1]


@_PG_INTEGRATION_SKIP
def test_concurrent_email_collision_allows_exactly_one(pg_sync_engines) -> None:
    _, app_engine, auth_sync_engine = pg_sync_engines
    provider = LocalTestAuthProvider(environment="test")
    shared_email = _unique_email("concurrent-collision")
    tokens = [
        provider.mint_test_token(subject=str(uuid.uuid4()), email=shared_email, email_confirmed=True),
        provider.mint_test_token(subject=str(uuid.uuid4()), email=shared_email.upper(), email_confirmed=True),
    ]

    def _attempt(tok: str) -> str:
        try:
            asyncio.run(
                sync_identity_from_access_token(
                    tok,
                    provider=provider,
                    auth_sync_engine=auth_sync_engine,
                    app_engine=app_engine,
                )
            )
            return "ok"
        except IdentityConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(_attempt, tokens))

    assert outcomes == ["conflict", "ok"]
