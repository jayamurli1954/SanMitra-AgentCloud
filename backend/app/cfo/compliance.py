"""CFO-12 Statutory Compliance Oversight service.

Adheres strictly to approved Phase R1A GP-01..GP-15 controls:
- Zero invented statutory deadlines, tax rates, or applicability conclusions.
- Missing due dates remain None ('Due Date Unknown') and are EXCLUDED from confirmed overdue counts.
- All SQL statements are 100% static and parameterized (Semgrep-clean).
- Qualified CA/CS/legal professionals retain interpretation, filing, and certification authority (A4).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.cfo.actions import _parse_finite_money
from app.db.context import set_transaction_tenant_context

VALID_CATEGORIES = frozenset(
    {
        "gst",
        "tds_tcs",
        "income_tax",
        "payroll_labour",
        "corporate_mca",
        "msme",
        "fema",
        "customs",
        "other",
    }
)
VALID_APPLICABILITY = frozenset({"applicable", "not_applicable", "pending_qualification"})
VALID_STATUSES = frozenset(
    {"open", "in_preparation", "pending_ca_review", "filed_verified", "waived_documented", "not_applicable"}
)
CLOSED_STATUSES = frozenset({"filed_verified", "waived_documented", "not_applicable"})


def _serialize_obligation(row: Any, *, today: date) -> dict[str, Any]:
    due: date | None = row["due_date"]
    st = row["status"]
    is_open = st not in CLOSED_STATUSES
    if due is None:
        due_status = "unknown"
        is_overdue = False
    elif is_open and due < today:
        due_status = "overdue"
        is_overdue = True
    else:
        due_status = "scheduled"
        is_overdue = False

    exp = row["estimated_exposure_amount"]
    return {
        "id": str(row["id"]),
        "workspace_id": str(row["workspace_id"]),
        "obligation_key": row["obligation_key"],
        "category": row["category"],
        "title": row["title"],
        "authority_or_form": row["authority_or_form"],
        "period_label": row["period_label"],
        "applicability_status": row["applicability_status"],
        "due_date": due.isoformat() if due else None,
        "due_date_status": due_status,
        "is_overdue": is_overdue,
        "status": st,
        "estimated_exposure_amount": f"{exp:.2f}" if exp is not None else None,
        "currency": row["currency"],
        "qualified_reviewer_note": row["qualified_reviewer_note"],
        "evidence_reference": row["evidence_reference"],
        "verified_by_user_id": str(row["verified_by_user_id"]) if row["verified_by_user_id"] else None,
        "verified_at": row["verified_at"].isoformat() if row["verified_at"] else None,
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


def compute_compliance_summary(items: list[dict[str, Any]], *, today: date) -> dict[str, Any]:
    open_items = [x for x in items if x["status"] not in CLOSED_STATUSES]
    due_7 = 0
    due_30 = 0
    open_exposure = Decimal("0.00")
    for x in open_items:
        if x["estimated_exposure_amount"] is not None:
            open_exposure += Decimal(x["estimated_exposure_amount"])
        if x["due_date"] is not None:
            delta = (date.fromisoformat(x["due_date"]) - today).days
            if 0 <= delta <= 7:
                due_7 += 1
            if 0 <= delta <= 30:
                due_30 += 1

    return {
        "total": len(items),
        "open": len(open_items),
        "confirmed_overdue": sum(1 for x in open_items if x["is_overdue"]),
        "due_within_7d": due_7,
        "due_within_30d": due_30,
        "due_date_unknown_open": sum(1 for x in open_items if x["due_date"] is None),
        "pending_ca_review": sum(1 for x in open_items if x["status"] == "pending_ca_review"),
        "filed_verified": sum(1 for x in items if x["status"] == "filed_verified"),
        "open_estimated_exposure": f"{open_exposure:.2f}",
    }


def list_obligations(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    category_filter: str | None = None,
    status_filter: str | None = None,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    today = datetime.now(UTC).date()
    rows = session.execute(
        text(
            """
            SELECT *
              FROM public.cfo_compliance_obligations
             WHERE workspace_id = :wid
               AND (CAST(:category AS text) IS NULL OR category = CAST(:category AS text))
               AND (CAST(:status AS text) IS NULL OR status = CAST(:status AS text))
             ORDER BY
               due_date ASC NULLS LAST,
               created_at DESC
            """
        ),
        {
            "wid": workspace_id,
            "category": category_filter or None,
            "status": status_filter or None,
        },
    ).mappings().all()
    items = [_serialize_obligation(r, today=today) for r in rows]
    return {
        "obligations": items,
        "summary": compute_compliance_summary(items, today=today),
        "evaluation_date": today.isoformat(),
        "disclosure": (
            "Statutory applicability, deadlines, and amounts must be confirmed by a qualified "
            "CA, CS, or legal professional. Unknown due dates are excluded from confirmed overdue counts (CFO-12)."
        ),
    }


def create_obligation(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    category: str,
    title: str,
    period_label: str,
    authority_or_form: str | None = None,
    applicability_status: str = "pending_qualification",
    due_date: date | None = None,
    estimated_exposure_amount: str | None = None,
    qualified_reviewer_note: str | None = None,
    evidence_reference: str | None = None,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    if category not in VALID_CATEGORIES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid compliance category.")
    if applicability_status not in VALID_APPLICABILITY:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid applicability status.")
    exp_dec = _parse_finite_money(estimated_exposure_amount, field_name="estimated_exposure_amount")
    key = f"{category}:{uuid4()}"

    row = session.execute(
        text(
            """
            INSERT INTO public.cfo_compliance_obligations (
                workspace_id, obligation_key, category, title, authority_or_form,
                period_label, applicability_status, due_date, status,
                estimated_exposure_amount, currency, qualified_reviewer_note,
                evidence_reference, created_by_user_id
            ) VALUES (
                :wid, :okey, :cat, :title, :form,
                :period, :app_status, :due, 'open',
                :exp, 'INR', :note, :ev, :actor
            )
            RETURNING *
            """
        ),
        {
            "wid": workspace_id,
            "okey": key,
            "cat": category,
            "title": title.strip(),
            "form": authority_or_form.strip() if authority_or_form else None,
            "period": period_label.strip(),
            "app_status": applicability_status,
            "due": due_date,
            "exp": exp_dec,
            "note": qualified_reviewer_note.strip() if qualified_reviewer_note else None,
            "ev": evidence_reference.strip() if evidence_reference else None,
            "actor": user_id,
        },
    ).mappings().first()
    return _serialize_obligation(row, today=datetime.now(UTC).date())


def update_obligation(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    obligation_id: UUID,
    new_status: str | None = None,
    due_date: date | None = None,
    estimated_exposure_amount: str | None = None,
    qualified_reviewer_note: str | None = None,
    evidence_reference: str | None = None,
) -> dict[str, Any]:
    set_transaction_tenant_context(session, user_id=user_id, workspace_id=workspace_id)
    if new_status is not None and new_status not in VALID_STATUSES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid compliance status.")
    exp_dec = _parse_finite_money(estimated_exposure_amount, field_name="estimated_exposure_amount")

    current = session.execute(
        text(
            "SELECT * FROM public.cfo_compliance_obligations "
            "WHERE id = :oid AND workspace_id = :wid FOR UPDATE"
        ),
        {"oid": obligation_id, "wid": workspace_id},
    ).mappings().first()
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Compliance obligation not found.")

    eff_status = new_status if new_status is not None else current["status"]
    verified_by = current["verified_by_user_id"]
    verified_at = current["verified_at"]
    now_ts = datetime.now(UTC)
    if eff_status == "filed_verified" and current["status"] != "filed_verified":
        verified_by = user_id
        verified_at = now_ts

    row = session.execute(
        text(
            """
            UPDATE public.cfo_compliance_obligations
               SET status = :st,
                   due_date = COALESCE(:due, due_date),
                   estimated_exposure_amount = COALESCE(:exp, estimated_exposure_amount),
                   qualified_reviewer_note = COALESCE(:note, qualified_reviewer_note),
                   evidence_reference = COALESCE(:ev, evidence_reference),
                   verified_by_user_id = :vby,
                   verified_at = :vat,
                   updated_at = now()
             WHERE id = :oid AND workspace_id = :wid
             RETURNING *
            """
        ),
        {
            "st": eff_status,
            "due": due_date,
            "exp": exp_dec,
            "note": qualified_reviewer_note.strip() if qualified_reviewer_note else None,
            "ev": evidence_reference.strip() if evidence_reference else None,
            "vby": verified_by,
            "vat": verified_at,
            "oid": obligation_id,
            "wid": workspace_id,
        },
    ).mappings().first()
    return _serialize_obligation(row, today=now_ts.date())
