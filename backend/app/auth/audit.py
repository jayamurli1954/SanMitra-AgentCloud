"""Phase 3B.2E persistent authentication audit writer (E-01)."""

import json
import logging
import uuid
from typing import Any, Literal

import anyio
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

logger = logging.getLogger("agentcloud.auth.audit")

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
MAX_METADATA_BYTES = 1024


def sanitize_auth_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Keep strictly allowlisted primitive metadata keys within bounded JSON size."""
    if not metadata:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in metadata.items():
        if key not in ALLOWED_METADATA_KEYS:
            raise ValueError(f"Disallowed auth audit metadata key: {key!r}")
        if not isinstance(value, (str, int, bool)) and value is not None:
            raise ValueError(f"Disallowed auth audit metadata value type for {key!r}")
        cleaned[key] = value
    encoded = json.dumps(cleaned, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_METADATA_BYTES:
        raise ValueError("Auth audit metadata exceeds maximum size limit")
    return cleaned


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
) -> uuid.UUID | None:
    """
    Persist one allowlisted authentication event via public.record_auth_audit_event()
    in its own short committed transaction so denied/failed events survive caller rollbacks.

    Audit failure NEVER restores revoked access or authorizes a denied operation.
    """
    if event_type not in ALLOWED_AUTH_EVENTS:
        raise ValueError(f"Disallowed auth audit event_type: {event_type!r}")
    if outcome not in ALLOWED_OUTCOMES:
        raise ValueError(f"Disallowed auth audit outcome: {outcome!r}")
    if actor_type not in ALLOWED_ACTOR_TYPES:
        raise ValueError(f"Disallowed auth audit actor_type: {actor_type!r}")
    if actor_type == "user" and actor_user_id is None:
        raise ValueError("actor_user_id is required when actor_type='user'")
    if actor_type == "system" and actor_user_id is not None:
        raise ValueError("actor_user_id must be None when actor_type='system'")
    if target_type is not None and target_type not in ALLOWED_TARGET_TYPES:
        raise ValueError(f"Disallowed auth audit target_type: {target_type!r}")

    safe_meta = sanitize_auth_metadata(metadata)
    meta_json = json.dumps(safe_meta, separators=(",", ":"))

    with Session(app_engine) as session:
        try:
            audit_id = session.execute(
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
            session.commit()
            return audit_id
        except DBAPIError as exc:
            session.rollback()
            logger.error(
                "auth_audit_persist_failed %s",
                json.dumps(
                    {"event_type": event_type, "outcome": outcome, "error_category": type(exc).__name__},
                    separators=(",", ":"),
                ),
            )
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
) -> uuid.UUID | None:
    """Non-blocking wrapper over record_auth_audit_event_sync()."""
    if app_engine is None:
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
        )
    )
