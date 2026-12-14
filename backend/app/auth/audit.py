"""Phase 3B.2E persistent authentication audit writer (E-01 / EI-R01 / EI-R02 / EI-R03)."""

from dataclasses import dataclass
import json
import logging
import re
import uuid
from typing import Any, Literal

import anyio
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth.provider import AuthConfigurationError, AuthError

logger = logging.getLogger("agentcloud.auth.audit")


class AuthAuditPersistenceError(AuthError):
    """Raised when mandatory persistent authentication audit storage fails (EI-R03)."""


ALLOWED_AUTH_EVENTS = frozenset(
    {
        "auth.identity.synced",
        "auth.identity.conflict",
        "auth.identity.disabled",
        "auth.session.created",
        "auth.session.reused",
        "auth.session.denied",
        "auth.logout.succeeded",
        "auth.logout_all.succeeded",
        "auth.provider.failure",
    }
)
ALLOWED_ACTOR_TYPES = frozenset({"user", "system"})
ALLOWED_OUTCOMES = frozenset({"success", "denied", "failure"})
ALLOWED_TARGET_TYPES = frozenset({"user", "auth_session", "provider"})
ALLOWED_METADATA_KEYS = frozenset(
    {
        "provider",
        "reason_code",
        "revoked_count",
        "provider_revoked",
        "session_outcome",
        "error_category",
        "http_status",
    }
)
_ALLOWED_PROVIDERS = frozenset({"supabase", "local_test"})
_ALLOWED_SESSION_OUTCOMES = frozenset(
    {"active", "revoked", "already_revoked", "already_expired", "expired", "not_found"}
)
_ALLOWED_REASON_CODES = frozenset(
    {
        "InvalidTokenError",
        "SessionRevokedError",
        "SessionExpiredError",
        "SessionConflictError",
        "SessionRetryableError",
        "AccountDisabledError",
        "EmailNotVerifiedError",
        "IdentityConflictError",
        "IdentitySyncError",
        "AuthProviderUnavailableError",
        "AuthConfigurationError",
        "AuthAuditPersistenceError",
        "audit_persistence_failure",
    }
)
MAX_METADATA_BYTES = 1024


@dataclass(frozen=True)
class _EventContract:
    actor_types: frozenset[str]
    outcomes: frozenset[str]
    target_types: frozenset[str]
    require_target_id: bool
    metadata_keys: frozenset[str]
    required_metadata_keys: frozenset[str]


_EVENT_CONTRACTS: dict[str, _EventContract] = {
    "auth.identity.synced": _EventContract(
        actor_types=frozenset({"user"}),
        outcomes=frozenset({"success"}),
        target_types=frozenset({"user"}),
        require_target_id=True,
        metadata_keys=frozenset({"provider"}),
        required_metadata_keys=frozenset({"provider"}),
    ),
    "auth.identity.conflict": _EventContract(
        actor_types=frozenset({"system"}),
        outcomes=frozenset({"denied"}),
        target_types=frozenset({"user"}),
        require_target_id=False,
        metadata_keys=frozenset({"error_category", "http_status"}),
        required_metadata_keys=frozenset({"error_category", "http_status"}),
    ),
    "auth.identity.disabled": _EventContract(
        actor_types=frozenset({"system"}),
        outcomes=frozenset({"denied"}),
        target_types=frozenset({"user"}),
        require_target_id=False,
        metadata_keys=frozenset({"error_category", "http_status"}),
        required_metadata_keys=frozenset({"error_category", "http_status"}),
    ),
    "auth.session.created": _EventContract(
        actor_types=frozenset({"user"}),
        outcomes=frozenset({"success"}),
        target_types=frozenset({"auth_session"}),
        require_target_id=True,
        metadata_keys=frozenset({"provider", "session_outcome"}),
        required_metadata_keys=frozenset({"provider", "session_outcome"}),
    ),
    "auth.session.reused": _EventContract(
        actor_types=frozenset({"user"}),
        outcomes=frozenset({"success"}),
        target_types=frozenset({"auth_session"}),
        require_target_id=True,
        metadata_keys=frozenset({"provider", "session_outcome"}),
        required_metadata_keys=frozenset({"provider", "session_outcome"}),
    ),
    "auth.session.denied": _EventContract(
        actor_types=frozenset({"user", "system"}),
        outcomes=frozenset({"denied"}),
        target_types=frozenset({"auth_session", "user"}),
        require_target_id=False,
        metadata_keys=frozenset({"reason_code", "http_status"}),
        required_metadata_keys=frozenset({"reason_code", "http_status"}),
    ),
    "auth.logout.succeeded": _EventContract(
        actor_types=frozenset({"user", "system"}),
        outcomes=frozenset({"success"}),
        target_types=frozenset({"auth_session"}),
        require_target_id=False,
        metadata_keys=frozenset({"session_outcome", "provider_revoked"}),
        required_metadata_keys=frozenset({"session_outcome", "provider_revoked"}),
    ),
    "auth.logout_all.succeeded": _EventContract(
        actor_types=frozenset({"user"}),
        outcomes=frozenset({"success"}),
        target_types=frozenset({"auth_session"}),
        require_target_id=True,
        metadata_keys=frozenset({"revoked_count", "provider_revoked"}),
        required_metadata_keys=frozenset({"revoked_count", "provider_revoked"}),
    ),
    "auth.provider.failure": _EventContract(
        actor_types=frozenset({"system"}),
        outcomes=frozenset({"failure"}),
        target_types=frozenset({"provider", "user"}),
        require_target_id=False,
        metadata_keys=frozenset({"error_category", "http_status"}),
        required_metadata_keys=frozenset({"error_category", "http_status"}),
    ),
}


def sanitize_auth_metadata(
    metadata: dict[str, Any] | None,
    *,
    allowed_keys: frozenset[str] = ALLOWED_METADATA_KEYS,
) -> dict[str, Any]:
    """
    Enforce strict allowlisted keys, primitive types, controlled enumerations,
    and bounded serialized size (EI-R01). Rejects nested objects, arrays, and
    uncontrolled free text.
    """
    if not metadata:
        return {}
    if not isinstance(metadata, dict):
        raise ValueError("Auth audit metadata must be a JSON object")

    cleaned: dict[str, Any] = {}
    for key, value in metadata.items():
        if key not in ALLOWED_METADATA_KEYS or key not in allowed_keys:
            raise ValueError(f"Disallowed auth audit metadata key: {key!r}")
        if isinstance(value, (dict, list, tuple, set)):
            raise ValueError(f"Nested metadata is not allowed for key: {key!r}")

        if key == "provider":
            if not isinstance(value, str) or value not in _ALLOWED_PROVIDERS:
                raise ValueError(f"Invalid provider metadata value: {value!r}")
        elif key == "session_outcome":
            if not isinstance(value, str) or value not in _ALLOWED_SESSION_OUTCOMES:
                raise ValueError(f"Invalid session_outcome metadata value: {value!r}")
        elif key in ("reason_code", "error_category"):
            if not isinstance(value, str) or value not in _ALLOWED_REASON_CODES:
                raise ValueError(f"Invalid controlled identifier for {key!r}")
        elif key == "revoked_count":
            if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > 100_000:
                raise ValueError("Invalid revoked_count metadata value")
        elif key == "http_status":
            if isinstance(value, bool) or not isinstance(value, int) or not (100 <= value <= 599):
                raise ValueError("Invalid http_status metadata value")
        elif key == "provider_revoked":
            if not isinstance(value, bool):
                raise ValueError("provider_revoked must be a boolean")

        cleaned[key] = value

    encoded = json.dumps(cleaned, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_METADATA_BYTES:
        raise ValueError("Auth audit metadata exceeds maximum size limit")
    return cleaned


def _verify_audit_role_on_session(session: Session) -> None:
    """Ensure audit writes execute strictly as restricted `agentcloud_app` (EI-R04)."""
    row = session.execute(
        text(
            """
            SELECT current_user, session_user, r.rolsuper, r.rolbypassrls
            FROM pg_catalog.pg_roles AS r
            WHERE r.rolname = current_user
            """
        )
    ).one_or_none()
    if row is None:
        raise AuthConfigurationError("Unable to verify audit database role.")
    current_role, session_role, is_super, bypass_rls = row
    if current_role != "agentcloud_app" or session_role != "agentcloud_app":
        raise AuthConfigurationError("Audit writer must connect strictly as agentcloud_app.")
    if is_super or bypass_rls:
        raise AuthConfigurationError("Audit writer role must not be superuser or bypass RLS.")


def _insert_auth_audit_event_on_session(
    session: Session,
    *,
    event_type: str,
    outcome: Literal["success", "denied", "failure"],
    actor_type: Literal["user", "system"],
    actor_user_id: uuid.UUID | None = None,
    target_type: Literal["user", "auth_session", "provider"] | None = None,
    target_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> uuid.UUID:
    """
    Internal transaction-aware audit insert executed on the caller's active SQLAlchemy Session
    (FE-02). Does NOT commit, rollback, or open a new connection.
    """
    contract = _EVENT_CONTRACTS.get(event_type)
    if contract is None or event_type not in ALLOWED_AUTH_EVENTS:
        raise ValueError(f"Disallowed auth audit event_type: {event_type!r}")
    if outcome not in contract.outcomes:
        raise ValueError(f"Disallowed outcome {outcome!r} for event {event_type!r}")
    if actor_type not in contract.actor_types:
        raise ValueError(f"Disallowed actor_type {actor_type!r} for event {event_type!r}")
    if actor_type == "user" and actor_user_id is None:
        raise ValueError("actor_user_id is required when actor_type='user'")
    if actor_type == "system" and actor_user_id is not None:
        raise ValueError("actor_user_id must be None when actor_type='system'")
    if target_type is not None and target_type not in contract.target_types:
        raise ValueError(f"Disallowed target_type {target_type!r} for event {event_type!r}")
    if contract.require_target_id and target_id is None:
        raise ValueError(f"target_id is required for event {event_type!r}")

    safe_meta = sanitize_auth_metadata(metadata, allowed_keys=contract.metadata_keys)
    missing_keys = contract.required_metadata_keys - safe_meta.keys()
    if missing_keys:
        raise ValueError(
            f"Missing required auth audit metadata keys for {event_type!r}: {sorted(missing_keys)}"
        )
    meta_json = json.dumps(safe_meta, separators=(",", ":"))

    return session.execute(
        text(
            """
            SELECT public.record_auth_audit_event(
                :p_actor_user_id,
                :p_actor_type,
                :p_event_type,
                :p_target_type,
                :p_target_id,
                :p_outcome,
                CAST(:p_metadata_sanitized AS jsonb)
            )
            """
        ).bindparams(
            p_actor_user_id=actor_user_id,
            p_actor_type=actor_type,
            p_event_type=event_type,
            p_target_type=target_type,
            p_target_id=target_id,
            p_outcome=outcome,
            p_metadata_sanitized=meta_json,
        )
    ).scalar_one()


def record_auth_audit_event_sync(
    app_engine: Engine,
    *,
    event_type: str,
    outcome: Literal["success", "denied", "failure"],
    actor_type: Literal["user", "system"],
    actor_user_id: uuid.UUID | None = None,
    target_type: Literal["user", "auth_session", "provider"] | None = None,
    target_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
    fail_closed: bool = False,
) -> uuid.UUID | None:
    """
    Persist one allowlisted authentication event via public.record_auth_audit_event()
    in its own short committed transaction (used for standalone denial/revocation audits).
    """
    with Session(app_engine) as session:
        try:
            _verify_audit_role_on_session(session)
            audit_id = _insert_auth_audit_event_on_session(
                session,
                event_type=event_type,
                outcome=outcome,
                actor_type=actor_type,
                actor_user_id=actor_user_id,
                target_type=target_type,
                target_id=target_id,
                metadata=metadata,
            )
            session.commit()
            return audit_id
        except (DBAPIError, AuthConfigurationError) as exc:
            session.rollback()
            logger.error(
                "auth_audit_persist_failed %s",
                json.dumps(
                    {
                        "event_type": event_type,
                        "outcome": outcome,
                        "error_category": type(exc).__name__,
                        "fail_closed": fail_closed,
                    },
                    separators=(",", ":"),
                ),
            )
            if fail_closed:
                raise AuthAuditPersistenceError("Authentication audit storage unavailable.") from exc
            return None


async def emit_auth_audit_event(
    app_engine: Engine | None,
    *,
    event_type: str,
    outcome: Literal["success", "denied", "failure"],
    actor_type: Literal["user", "system"],
    actor_user_id: uuid.UUID | None = None,
    target_type: Literal["user", "auth_session", "provider"] | None = None,
    target_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
    fail_closed: bool = False,
) -> uuid.UUID | None:
    """Non-blocking wrapper over record_auth_audit_event_sync()."""
    if app_engine is None:
        if fail_closed:
            raise AuthAuditPersistenceError("Authentication audit storage unavailable.")
        return None
    return await anyio.to_thread.run_sync(
        lambda: record_auth_audit_event_sync(
            app_engine,
            event_type=event_type,
            outcome=outcome,
            actor_type=actor_type,
            actor_user_id=actor_user_id,
            target_type=target_type,
            target_id=target_id,
            metadata=metadata,
            fail_closed=fail_closed,
        )
    )
