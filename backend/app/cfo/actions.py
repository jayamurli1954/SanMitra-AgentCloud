"""CFO-17 early-warning signals & CFO-18 action management service.

Enforces approved Phase R1A financial-domain controls:
- Idempotent warning/action episode syncing (never duplicates on refresh).
- Separate recommendation, task, and outcome states (CFO-18 §4.1).
- Four independent dates: work_completed_date, completion_claimed_at, evidence_accepted_at, closed_at.
- Independent verification required before independently_verified / closed / verified_* outcome (CR-18-04):
  owner cannot self-approve closure.
- Original due date preserved across deadline revisions (MC-18-04).
- Unknown due dates separately counted outside overdue totals (Phase 2 / GP-04).
- Finite Decimal monetary checks with no NaN/Infinity (FI-P02).
- Append-only history audit trail for every transition (CFO-18 §3).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
import json
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.cfo.service import get_cfo_intelligence
from app.db.context import set_transaction_tenant_context

VALID_RECOMMENDATION_STATES = frozenset({"awaiting_decision", "approved", "deferred", "rejected"})
VALID_TASK_STATES = frozenset(
    {
        "awaiting_acceptance",
        "active",
        "blocked",
        "completion_claimed",
        "returned",
        "independently_verified",
        "closed",
        "cancelled",
        "reopened",
    }
)
VALID_OUTCOME_STATES = frozenset(
    {"immature", "unverified", "verified_favourable", "verified_adverse", "unchanged", "disputed"}
)
CLOSED_TASK_STATES = frozenset({"closed", "cancelled"})
OPEN_TASK_STATES = VALID_TASK_STATES - CLOSED_TASK_STATES
INDEPENDENT_VERIFICATION_STATES = frozenset({"independently_verified", "closed"})
VERIFIED_OUTCOME_STATES = frozenset({"verified_favourable", "verified_adverse", "unchanged"})

# Permitted deterministic task-state transitions (CR-18-03).
PERMITTED_TASK_TRANSITIONS: dict[str, frozenset[str]] = {
    "awaiting_acceptance": frozenset({"active", "blocked", "cancelled"}),
    "active": frozenset({"blocked", "completion_claimed", "cancelled"}),
    "blocked": frozenset({"active", "cancelled"}),
    "completion_claimed": frozenset({"returned", "independently_verified", "cancelled"}),
    "returned": frozenset({"active", "completion_claimed", "cancelled"}),
    "independently_verified": frozenset({"closed", "reopened"}),
    "closed": frozenset({"reopened"}),
    "cancelled": frozenset({"reopened"}),
    "reopened": frozenset({"active", "blocked", "cancelled"}),
}

_ACTION_TITLES: dict[str, str] = {
    "CLOSE_7D_FUNDING_GAP": "Close 7-day indicative funding gap",
    "COLLECT_OVERDUE_AR": "Collect confirmed overdue receivables",
    "REVIEW_OVERDUE_AP": "Review confirmed overdue payables",
    "COMPLETE_DUE_DATES": "Complete missing due dates",
    "MAINTAIN_CADENCE": "Maintain reporting cadence",
}

# Map heuristic risk codes to readiness state (unknown/unreconciled are never claimed verified).
_READINESS_BY_CODE: dict[str, str] = {
    "UNRECONCILED_CONTROL_TOTAL": "conditional",
    "INCOMPLETE_FYTD_DATA": "incomplete",
    "UNKNOWN_DUE_DATES_AR": "conditional",
    "UNKNOWN_DUE_DATES_AP": "conditional",
}


def _parse_finite_money(val: str | Decimal | None, *, field_name: str) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        dec = val if isinstance(val, Decimal) else Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{field_name} must be a finite decimal amount.",
        ) from None
    if not dec.is_finite():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{field_name} must be a finite decimal amount.",
        )
    if dec.as_tuple().exponent < -2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{field_name} supports at most 2 decimal places.",
        )
    return dec.quantize(Decimal("0.01"))


def _serialize_warning(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "workspace_id": str(row["workspace_id"]),
        "source_upload_id": str(row["source_upload_id"]),
        "episode_key": row["episode_key"],
        "signal_code": row["signal_code"],
        "severity": row["severity"],
        "readiness_state": row["readiness_state"],
        "status": row["status"],
        "observed_value": row["observed_value"],
        "threshold_rule": row["threshold_rule"],
        "risk_policy_version": row["risk_policy_version"],
        "as_of_date": row["as_of_date"].isoformat(),
        "evaluation_date": row["evaluation_date"].isoformat(),
        "rationale": row["rationale"],
        "lineage": row["lineage_json"],
        "acknowledged_by_user_id": str(row["acknowledged_by_user_id"]) if row["acknowledged_by_user_id"] else None,
        "acknowledged_at": row["acknowledged_at"].isoformat() if row["acknowledged_at"] else None,
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


def _serialize_action(row: Any, *, today: date) -> dict[str, Any]:
    due = row["current_due_date"]
    is_open = row["task_state"] in OPEN_TASK_STATES
    is_overdue = bool(is_open and due is not None and due < today)
    due_status = "unknown" if due is None else ("overdue" if is_overdue else "scheduled")
    return {
        "id": str(row["id"]),
        "workspace_id": str(row["workspace_id"]),
        "source_upload_id": str(row["source_upload_id"]),
        "warning_signal_id": str(row["warning_signal_id"]) if row["warning_signal_id"] else None,
        "action_key": row["action_key"],
        "action_code": row["action_code"],
        "title": row["title"],
        "description": row["description"],
        "priority": row["priority"],
        "recommendation_state": row["recommendation_state"],
        "task_state": row["task_state"],
        "outcome_state": row["outcome_state"],
        "owner_user_id": str(row["owner_user_id"]) if row["owner_user_id"] else None,
        "independent_reviewer_user_id": (
            str(row["independent_reviewer_user_id"]) if row["independent_reviewer_user_id"] else None
        ),
        "original_due_date": row["original_due_date"].isoformat() if row["original_due_date"] else None,
        "current_due_date": due.isoformat() if due else None,
        "due_date_status": due_status,
        "is_overdue": is_overdue,
        "work_completed_date": row["work_completed_date"].isoformat() if row["work_completed_date"] else None,
        "completion_claimed_at": row["completion_claimed_at"].isoformat() if row["completion_claimed_at"] else None,
        "evidence_accepted_at": row["evidence_accepted_at"].isoformat() if row["evidence_accepted_at"] else None,
        "closed_at": row["closed_at"].isoformat() if row["closed_at"] else None,
        "evidence_reference": row["evidence_reference"],
        "outcome_note": row["outcome_note"],
        "expected_impact_amount": (
            f"{row['expected_impact_amount']:.2f}" if row["expected_impact_amount"] is not None else None
        ),
        "verified_outcome_amount": (
            f"{row['verified_outcome_amount']:.2f}" if row["verified_outcome_amount"] is not None else None
        ),
        "currency": row["currency"],
        "lineage": row["lineage_json"],
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


def _record_history(
    session: Session,
    *,
    workspace_id: UUID,
    action_id: UUID,
    actor_user_id: UUID,
    transition_type: str,
    old_value: dict[str, Any],
    new_value: dict[str, Any],
    reason: str,
    effective_at: datetime | None = None,
) -> None:
    session.execute(
        text(
            """
            INSERT INTO public.cfo_action_history (
                workspace_id, action_id, actor_user_id, transition_type,
                old_value_json, new_value_json, reason, effective_at
            ) VALUES (
                :wid, :aid, :actor, :ttype,
                CAST(:old_v AS jsonb), CAST(:new_v AS jsonb), :reason, COALESCE(:eff, now())
            )
            """
        ),
        {
            "wid": workspace_id,
            "aid": action_id,
            "actor": actor_user_id,
            "ttype": transition_type,
            "old_v": json.dumps(old_value),
            "new_v": json.dumps(new_value),
            "reason": reason.strip()[:500],
            "eff": effective_at,
        },
    )


def sync_warnings_and_actions(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
    session_ref: tuple[str, str, str],
    evaluation_date: date | None = None,
) -> dict[str, Any]:
    """Idempotently persist CFO-17 risks and CFO-18 actions derived from an accepted upload."""
    intel = get_cfo_intelligence(
        session,
        user_id=user_id,
        workspace_id=workspace_id,
        upload_id=upload_id,
        session_ref=session_ref,
        evaluation_date=evaluation_date,
    )
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)

    lin = intel["lineage"]
    company_id = lin["company_id"]
    as_of = date.fromisoformat(lin["as_of_date"])
    eval_dt = date.fromisoformat(lin["evaluation_date"])
    policy_ver = lin["risk_policy_version"]
    base_lineage = {
        "upload_id": lin["upload_id"],
        "upload_version": lin["upload_version"],
        "content_sha256": lin["content_sha256"],
        "company_id": company_id,
        "as_of_date": lin["as_of_date"],
        "evaluation_date": lin["evaluation_date"],
        "intelligence_engine_version": lin["intelligence_engine_version"],
        "risk_policy_version": policy_ver,
    }

    warnings_created = 0
    for risk in intel["risks"]:
        code = risk["code"]
        episode_key = f"{company_id}:{code}:{lin['as_of_date']}:{policy_ver}"
        readiness = _READINESS_BY_CODE.get(code, "verified")
        res = session.execute(
            text(
                """
                INSERT INTO public.cfo_warning_signals (
                    workspace_id, source_upload_id, episode_key, signal_code,
                    severity, readiness_state, status, observed_value,
                    threshold_rule, risk_policy_version, as_of_date,
                    evaluation_date, rationale, lineage_json, created_by_user_id
                ) VALUES (
                    :wid, :uid, :ekey, :code,
                    :sev, :readiness, 'detected', :obs,
                    :rule, :pver, :asof,
                    :evaldt, :rat, CAST(:lin AS jsonb), :actor
                )
                ON CONFLICT (workspace_id, episode_key) DO NOTHING
                RETURNING id
                """
            ),
            {
                "wid": workspace_id,
                "uid": upload_id,
                "ekey": episode_key,
                "code": code,
                "sev": risk["severity"],
                "readiness": readiness,
                "obs": str(risk["observed"]),
                "rule": str(risk["threshold"]),
                "pver": policy_ver,
                "asof": as_of,
                "evaldt": eval_dt,
                "rat": str(risk["message"]),
                "lin": json.dumps(base_lineage),
                "actor": user_id,
            },
        ).first()
        if res is not None:
            warnings_created += 1

    actions_created = 0
    for act in intel["management_actions"]:
        code = act["code"]
        action_key = f"{company_id}:{code}:{lin['as_of_date']}:{policy_ver}"
        title = _ACTION_TITLES.get(code, code.replace("_", " ").title())
        res = session.execute(
            text(
                """
                INSERT INTO public.cfo_management_actions (
                    workspace_id, source_upload_id, action_key, action_code,
                    title, description, priority, recommendation_state,
                    task_state, outcome_state, currency, lineage_json, created_by_user_id
                ) VALUES (
                    :wid, :uid, :akey, :code,
                    :title, :desc, :prio, 'awaiting_decision',
                    'awaiting_acceptance', 'immature', :curr, CAST(:lin AS jsonb), :actor
                )
                ON CONFLICT (workspace_id, action_key) DO NOTHING
                RETURNING id
                """
            ),
            {
                "wid": workspace_id,
                "uid": upload_id,
                "akey": action_key,
                "code": code,
                "title": title,
                "desc": act["action"],
                "prio": act["priority"],
                "curr": lin["currency"],
                "lin": json.dumps(base_lineage),
                "actor": user_id,
            },
        ).first()
        if res is not None:
            actions_created += 1
            _record_history(
                session,
                workspace_id=workspace_id,
                action_id=res[0],
                actor_user_id=user_id,
                transition_type="created",
                old_value={},
                new_value={
                    "recommendation_state": "awaiting_decision",
                    "task_state": "awaiting_acceptance",
                    "outcome_state": "immature",
                    "source_upload_id": str(upload_id),
                },
                reason=f"Synced deterministically from upload v{lin['upload_version']} ({lin['as_of_date']}).",
            )

    return {
        "upload_id": str(upload_id),
        "warnings_created": warnings_created,
        "warnings_total_in_snapshot": len(intel["risks"]),
        "actions_created": actions_created,
        "actions_total_in_snapshot": len(intel["management_actions"]),
    }


def list_warnings(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    status_filter: str | None = None,
    severity_filter: str | None = None,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    clauses = ["workspace_id = :wid"]
    params: dict[str, Any] = {"wid": workspace_id}
    if status_filter:
        clauses.append("status = :status")
        params["status"] = status_filter
    if severity_filter:
        clauses.append("severity = :severity")
        params["severity"] = severity_filter
    where_sql = " AND ".join(clauses)
    rows = session.execute(
        text(
            f"""
            SELECT *
              FROM public.cfo_warning_signals
             WHERE {where_sql}
             ORDER BY
               CASE severity
                 WHEN 'critical' THEN 0
                 WHEN 'high' THEN 1
                 WHEN 'medium' THEN 2
                 WHEN 'low' THEN 3
                 ELSE 4
               END ASC,
               created_at DESC
            """
        ),
        params,
    ).mappings().all()
    return {
        "warnings": [_serialize_warning(r) for r in rows],
        "total": len(rows),
    }


def acknowledge_warning(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    warning_id: UUID,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    row = session.execute(
        text(
            """
            UPDATE public.cfo_warning_signals
               SET status = CASE WHEN status = 'detected' THEN 'acknowledged' ELSE status END,
                   acknowledged_by_user_id = COALESCE(acknowledged_by_user_id, :actor),
                   acknowledged_at = COALESCE(acknowledged_at, now()),
                   updated_at = now()
             WHERE id = :wid_sig AND workspace_id = :wid
             RETURNING *
            """
        ),
        {"wid_sig": warning_id, "wid": workspace_id, "actor": user_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warning signal not found.")
    return _serialize_warning(row)


def list_actions(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    today = datetime.now(UTC).date()
    rows = session.execute(
        text(
            """
            SELECT *
              FROM public.cfo_management_actions
             WHERE workspace_id = :wid
             ORDER BY
               CASE priority
                 WHEN 'critical' THEN 0
                 WHEN 'high' THEN 1
                 WHEN 'medium' THEN 2
                 ELSE 3
               END ASC,
               created_at DESC
            """
        ),
        {"wid": workspace_id},
    ).mappings().all()
    serialized = [_serialize_action(r, today=today) for r in rows]
    open_items = [a for a in serialized if a["task_state"] in OPEN_TASK_STATES]
    summary = {
        "total": len(serialized),
        "open": len(open_items),
        "overdue": sum(1 for a in open_items if a["is_overdue"]),
        "due_date_unknown_open": sum(1 for a in open_items if a["current_due_date"] is None),
        "awaiting_decision": sum(1 for a in serialized if a["recommendation_state"] == "awaiting_decision"),
        "independently_verified": sum(1 for a in serialized if a["task_state"] == "independently_verified"),
        "closed": sum(1 for a in serialized if a["task_state"] == "closed"),
    }
    return {"actions": serialized, "summary": summary, "evaluation_date": today.isoformat()}


def create_custom_action(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    source_upload_id: UUID,
    title: str,
    description: str,
    priority: str,
    due_date: date | None = None,
    warning_signal_id: UUID | None = None,
    expected_impact_amount: str | None = None,
    owner_user_id: UUID | None = None,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    if priority not in ("low", "medium", "high", "critical"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid priority.")
    impact_dec = _parse_finite_money(expected_impact_amount, field_name="expected_impact_amount")

    upload_row = session.execute(
        text(
            "SELECT id, version_number, content_sha256, company_id, as_of_date, currency "
            "FROM public.financial_uploads WHERE id = :uid AND workspace_id = :wid"
        ),
        {"uid": source_upload_id, "wid": workspace_id},
    ).mappings().first()
    if upload_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source upload not found.")

    if warning_signal_id is not None:
        ws_exists = session.execute(
            text("SELECT 1 FROM public.cfo_warning_signals WHERE id = :sid AND workspace_id = :wid"),
            {"sid": warning_signal_id, "wid": workspace_id},
        ).first()
        if ws_exists is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warning signal not found.")

    action_key = f"custom:{uuid4()}"
    lineage = {
        "upload_id": str(upload_row["id"]),
        "upload_version": int(upload_row["version_number"]),
        "content_sha256": upload_row["content_sha256"],
        "company_id": upload_row["company_id"],
        "as_of_date": upload_row["as_of_date"].isoformat() if upload_row["as_of_date"] else None,
        "origin": "manual_management_action",
    }
    row = session.execute(
        text(
            """
            INSERT INTO public.cfo_management_actions (
                workspace_id, source_upload_id, warning_signal_id, action_key,
                action_code, title, description, priority, recommendation_state,
                task_state, outcome_state, owner_user_id, original_due_date,
                current_due_date, expected_impact_amount, currency,
                lineage_json, created_by_user_id
            ) VALUES (
                :wid, :uid, :wsid, :akey,
                'CUSTOM', :title, :desc, :prio, 'awaiting_decision',
                'awaiting_acceptance', 'immature', :owner, :due,
                :due, :impact, :curr, CAST(:lin AS jsonb), :actor
            )
            RETURNING *
            """
        ),
        {
            "wid": workspace_id,
            "uid": source_upload_id,
            "wsid": warning_signal_id,
            "akey": action_key,
            "title": title.strip(),
            "desc": description.strip(),
            "prio": priority,
            "owner": owner_user_id,
            "due": due_date,
            "impact": impact_dec,
            "curr": upload_row["currency"] or "INR",
            "lin": json.dumps(lineage),
            "actor": user_id,
        },
    ).mappings().first()

    _record_history(
        session,
        workspace_id=workspace_id,
        action_id=row["id"],
        actor_user_id=user_id,
        transition_type="created",
        old_value={},
        new_value={"title": title.strip(), "priority": priority, "due_date": due_date.isoformat() if due_date else None},
        reason="Manual management action created.",
    )
    return _serialize_action(row, today=datetime.now(UTC).date())


def decide_recommendation(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    action_id: UUID,
    recommendation_state: str,
    reason: str,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    if recommendation_state not in VALID_RECOMMENDATION_STATES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid recommendation state.")
    if not reason.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Decision reason is required.")

    current = session.execute(
        text("SELECT * FROM public.cfo_management_actions WHERE id = :aid AND workspace_id = :wid FOR UPDATE"),
        {"aid": action_id, "wid": workspace_id},
    ).mappings().first()
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Management action not found.")

    if recommendation_state == "rejected" and current["task_state"] not in ("awaiting_acceptance", "cancelled"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A rejected recommendation cannot remain active or completed (CFO-18 §4.1).",
        )

    updated = session.execute(
        text(
            """
            UPDATE public.cfo_management_actions
               SET recommendation_state = :rstate,
                   updated_at = now()
             WHERE id = :aid AND workspace_id = :wid
             RETURNING *
            """
        ),
        {"rstate": recommendation_state, "aid": action_id, "wid": workspace_id},
    ).mappings().first()

    _record_history(
        session,
        workspace_id=workspace_id,
        action_id=action_id,
        actor_user_id=user_id,
        transition_type="recommendation_decided",
        old_value={"recommendation_state": current["recommendation_state"]},
        new_value={"recommendation_state": recommendation_state},
        reason=reason,
    )
    return _serialize_action(updated, today=datetime.now(UTC).date())


def transition_action_task(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    action_id: UUID,
    new_task_state: str,
    reason: str,
    owner_user_id: UUID | None = None,
    work_completed_date: date | None = None,
    evidence_reference: str | None = None,
    current_due_date: date | None = None,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    if new_task_state not in VALID_TASK_STATES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid task state.")
    if not reason.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Transition reason is required.")

    current = session.execute(
        text("SELECT * FROM public.cfo_management_actions WHERE id = :aid AND workspace_id = :wid FOR UPDATE"),
        {"aid": action_id, "wid": workspace_id},
    ).mappings().first()
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Management action not found.")

    old_state = current["task_state"]
    if new_task_state != old_state:
        allowed = PERMITTED_TASK_TRANSITIONS.get(old_state, frozenset())
        if new_task_state not in allowed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Transition from '{old_state}' to '{new_task_state}' is not permitted (CR-18-03).",
            )

    if current["recommendation_state"] == "rejected" and new_task_state not in ("awaiting_acceptance", "cancelled"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rejected recommendations cannot enter active or completed task states.",
        )

    effective_owner = owner_user_id if owner_user_id is not None else current["owner_user_id"]
    reviewer_id = current["independent_reviewer_user_id"]
    now_ts = datetime.now(UTC)
    claimed_at = current["completion_claimed_at"]
    accepted_at = current["evidence_accepted_at"]
    closed_at = current["closed_at"]

    if new_task_state == "completion_claimed" and old_state != "completion_claimed":
        claimed_at = now_ts

    if new_task_state in INDEPENDENT_VERIFICATION_STATES:
        # CR-18-04: Owner cannot self-approve independent verification or closure.
        if effective_owner is not None and effective_owner == user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Action owner cannot self-approve independent verification or closure (CFO-18 CR-18-04).",
            )
        reviewer_id = user_id
        if accepted_at is None:
            accepted_at = now_ts
        if new_task_state == "closed":
            closed_at = now_ts

    # Preserve original_due_date once set (MC-18-04).
    orig_due = current["original_due_date"]
    next_due = current_due_date if current_due_date is not None else current["current_due_date"]
    if orig_due is None and next_due is not None:
        orig_due = next_due

    updated = session.execute(
        text(
            """
            UPDATE public.cfo_management_actions
               SET task_state = :tstate,
                   owner_user_id = :owner,
                   independent_reviewer_user_id = :reviewer,
                   original_due_date = :orig_due,
                   current_due_date = :curr_due,
                   work_completed_date = COALESCE(:work_dt, work_completed_date),
                   completion_claimed_at = :claimed_at,
                   evidence_accepted_at = :accepted_at,
                   closed_at = :closed_at,
                   evidence_reference = COALESCE(:ev_ref, evidence_reference),
                   updated_at = now()
             WHERE id = :aid AND workspace_id = :wid
             RETURNING *
            """
        ),
        {
            "tstate": new_task_state,
            "owner": effective_owner,
            "reviewer": reviewer_id,
            "orig_due": orig_due,
            "curr_due": next_due,
            "work_dt": work_completed_date,
            "claimed_at": claimed_at,
            "accepted_at": accepted_at,
            "closed_at": closed_at,
            "ev_ref": evidence_reference.strip() if evidence_reference else None,
            "aid": action_id,
            "wid": workspace_id,
        },
    ).mappings().first()

    _record_history(
        session,
        workspace_id=workspace_id,
        action_id=action_id,
        actor_user_id=user_id,
        transition_type="task_state_changed" if new_task_state != old_state else "owner_assigned",
        old_value={
            "task_state": old_state,
            "owner_user_id": str(current["owner_user_id"]) if current["owner_user_id"] else None,
            "current_due_date": current["current_due_date"].isoformat() if current["current_due_date"] else None,
        },
        new_value={
            "task_state": new_task_state,
            "owner_user_id": str(effective_owner) if effective_owner else None,
            "current_due_date": next_due.isoformat() if next_due else None,
            "independent_reviewer_user_id": str(reviewer_id) if reviewer_id else None,
        },
        reason=reason,
    )
    return _serialize_action(updated, today=now_ts.date())


def record_action_outcome(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    action_id: UUID,
    outcome_state: str,
    verified_outcome_amount: str | None = None,
    outcome_note: str | None = None,
    evidence_reference: str | None = None,
    reason: str = "Outcome recorded.",
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    if outcome_state not in VALID_OUTCOME_STATES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid outcome state.")
    amount_dec = _parse_finite_money(verified_outcome_amount, field_name="verified_outcome_amount")

    current = session.execute(
        text("SELECT * FROM public.cfo_management_actions WHERE id = :aid AND workspace_id = :wid FOR UPDATE"),
        {"aid": action_id, "wid": workspace_id},
    ).mappings().first()
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Management action not found.")

    if outcome_state in VERIFIED_OUTCOME_STATES and current["owner_user_id"] == user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Action owner cannot self-verify financial outcomes (CFO-18 CR-18-04).",
        )

    updated = session.execute(
        text(
            """
            UPDATE public.cfo_management_actions
               SET outcome_state = :ostate,
                   verified_outcome_amount = :oamt,
                   outcome_note = COALESCE(:onote, outcome_note),
                   evidence_reference = COALESCE(:ev_ref, evidence_reference),
                   updated_at = now()
             WHERE id = :aid AND workspace_id = :wid
             RETURNING *
            """
        ),
        {
            "ostate": outcome_state,
            "oamt": amount_dec,
            "onote": outcome_note.strip() if outcome_note else None,
            "ev_ref": evidence_reference.strip() if evidence_reference else None,
            "aid": action_id,
            "wid": workspace_id,
        },
    ).mappings().first()

    _record_history(
        session,
        workspace_id=workspace_id,
        action_id=action_id,
        actor_user_id=user_id,
        transition_type="outcome_recorded",
        old_value={
            "outcome_state": current["outcome_state"],
            "verified_outcome_amount": (
                f"{current['verified_outcome_amount']:.2f}" if current["verified_outcome_amount"] is not None else None
            ),
        },
        new_value={
            "outcome_state": outcome_state,
            "verified_outcome_amount": f"{amount_dec:.2f}" if amount_dec is not None else None,
        },
        reason=reason,
    )
    return _serialize_action(updated, today=datetime.now(UTC).date())


def get_action_history(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    action_id: UUID,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    exists = session.execute(
        text("SELECT 1 FROM public.cfo_management_actions WHERE id = :aid AND workspace_id = :wid"),
        {"aid": action_id, "wid": workspace_id},
    ).first()
    if exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Management action not found.")

    rows = session.execute(
        text(
            """
            SELECT id, action_id, actor_user_id, transition_type,
                   old_value_json, new_value_json, reason, effective_at, recorded_at
              FROM public.cfo_action_history
             WHERE workspace_id = :wid AND action_id = :aid
             ORDER BY recorded_at DESC
            """
        ),
        {"wid": workspace_id, "aid": action_id},
    ).mappings().all()
    return {
        "action_id": str(action_id),
        "history": [
            {
                "id": str(r["id"]),
                "actor_user_id": str(r["actor_user_id"]),
                "transition_type": r["transition_type"],
                "old_value": r["old_value_json"],
                "new_value": r["new_value_json"],
                "reason": r["reason"],
                "effective_at": r["effective_at"].isoformat(),
                "recorded_at": r["recorded_at"].isoformat(),
            }
            for r in rows
        ],
    }
