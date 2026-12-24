"""CFO-13 Executive Board Pack integrator.

Combines validated outputs from existing deterministic engines without duplicating
specialist methodologies or inventing missing figures (CFO-13 §1, GP-01..GP-15):
- CFO-01/02/05/06 snapshot diagnostics & Business Brief (from get_cfo_intelligence)
- CFO-04 13-week rolling cash ladder summary (from compute_treasury_and_working_capital)
- CFO-17 persisted early-warning signal counts & top open alerts
- CFO-18 persisted management action summary (with Due Date Unknown separated)
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.cfo.actions import list_actions, list_warnings
from app.cfo.compliance import list_obligations
from app.cfo.formatting import escape_markdown, format_inr
from app.cfo.service import (
    _load_consistent_snapshot,
    _require_valid_session_ref,
    _revalidate_delivery_authz,
    get_cfo_intelligence,
)
from app.cfo.treasury_wc import compute_treasury_and_working_capital

BOARD_PACK_VERSION = "1.0.0"


def render_board_pack_markdown(pack: dict[str, Any]) -> str:
    lin = pack["lineage"]
    exec_sum = pack["executive_summary"]
    tr = pack["treasury_summary"]
    ws = pack["warnings_summary"]
    acts = pack["actions_summary"]
    comp = pack["compliance_summary"]

    co = escape_markdown(lin["company_name"])
    lines = [
        f"# Executive Board Pack — {co}",
        f"**Company ID:** {escape_markdown(lin['company_id'])} | **As Of:** {lin['as_of_date']} | **Evaluation Date:** {lin['evaluation_date']} | **Currency:** {lin['currency']} | **Board Pack:** v{pack['board_pack_version']}",
        "",
        "## 1. Snapshot Financial Position",
        f"- Reported Cash & Bank: {format_inr(Decimal(exec_sum['reported_cash_and_bank']))}",
        f"- Total Receivables: {format_inr(Decimal(exec_sum['receivables_total']))} (Confirmed Overdue: {format_inr(Decimal(exec_sum['receivables_overdue']))})",
        f"- Total Payables: {format_inr(Decimal(exec_sum['payables_total']))} (Confirmed Overdue: {format_inr(Decimal(exec_sum['payables_overdue']))})",
        f"- Net Trade Exposure (AR - AP): {format_inr(Decimal(exec_sum['net_trade_exposure']))}",
        f"- Reconciliation Status: AR={exec_sum['ar_reconciliation_status']}, AP={exec_sum['ap_reconciliation_status']}",
        "",
        "## 2. 13-Week Liquidity Outlook (CFO-04)",
        f"- Minimum Projected Cash: {format_inr(Decimal(tr['minimum_projected_cash']))} (Week {tr['minimum_projected_cash_week']})",
        f"- Earliest Negative Week: {tr['earliest_negative_week'] if tr['earliest_negative_week'] is not None else 'None'}",
        f"- Peak Buffer Gap: {format_inr(Decimal(tr['peak_buffer_gap']))} (Buffer: {format_inr(Decimal(tr['minimum_cash_buffer']))})",
        "",
        "## 3. Early-Warning Signals (CFO-17)",
        f"- Total Persisted Warnings: {ws['total']} | Active (Non-Closed): {ws['active']} | High/Critical: {ws['high_or_critical']}",
        "",
        "## 4. Management Action Tracker (CFO-18)",
        f"- Total Actions: {acts['total']} | Open: {acts['open']} | Overdue: {acts['overdue']} | Due Date Unknown: {acts['due_date_unknown_open']}",
        f"- Awaiting Decision: {acts['awaiting_decision']} | Independently Verified: {acts['independently_verified']} | Closed: {acts['closed']}",
        "",
        "## 5. Statutory Compliance Oversight (CFO-12)",
        f"- Total Obligations: {comp['total']} | Open: {comp['open']} | Confirmed Overdue: {comp['confirmed_overdue']} | Due Date Unknown: {comp['due_date_unknown_open']}",
        f"- Pending CA Review: {comp['pending_ca_review']} | Filed & Verified: {comp['filed_verified']} | Open Exposure: {format_inr(Decimal(comp['open_estimated_exposure']))}",
        "",
        "## 6. Governance & Authority Disclosure",
        f"- {pack['disclosure']}",
    ]
    return "\n".join(lines)


def build_board_pack(
    session: Session,
    *,
    user_id: UUID,
    workspace_id: UUID,
    upload_id: UUID,
    session_ref: tuple[str, str, str],
    evaluation_date: date | None = None,
    minimum_cash_buffer: Decimal = Decimal("0.00"),
) -> dict[str, Any]:
    validated_ref = _require_valid_session_ref(session_ref)

    intel = get_cfo_intelligence(
        session,
        user_id=user_id,
        workspace_id=workspace_id,
        upload_id=upload_id,
        session_ref=validated_ref,
        evaluation_date=evaluation_date,
    )
    upload_in, items_in = _load_consistent_snapshot(
        session, user_id=user_id, workspace_id=workspace_id, upload_id=upload_id
    )
    twc = compute_treasury_and_working_capital(
        upload_in,
        items_in,
        evaluation_date=evaluation_date,
        minimum_cash_buffer=minimum_cash_buffer,
    )
    warns_res = list_warnings(session, user_id=user_id, workspace_id=workspace_id)
    acts_res = list_actions(session, user_id=user_id, workspace_id=workspace_id)
    comp_res = list_obligations(session, user_id=user_id, workspace_id=workspace_id)

    _revalidate_delivery_authz(session, user_id=user_id, session_ref=validated_ref, workspace_id=workspace_id)

    warn_list = warns_res["warnings"]
    active_warns = [w for w in warn_list if w["status"] != "closed"]
    high_crit = [w for w in active_warns if w["severity"] in ("high", "critical")]

    tr = twc["treasury_cfo04"]
    pack: dict[str, Any] = {
        "board_pack_version": BOARD_PACK_VERSION,
        "lineage": intel["lineage"],
        "executive_summary": {
            "reported_cash_and_bank": intel["cash_and_liquidity"]["reported_cash_and_bank"],
            "receivables_total": intel["receivables"]["total_outstanding"],
            "receivables_overdue": intel["receivables"]["confirmed_overdue"]["total"],
            "receivables_due_unknown_total": intel["receivables"]["due_date_unknown"]["total"],
            "payables_total": intel["payables"]["total_outstanding"],
            "payables_overdue": intel["payables"]["confirmed_overdue"]["total"],
            "payables_due_unknown_total": intel["payables"]["due_date_unknown"]["total"],
            "net_trade_exposure": intel["working_capital_exposure"]["net_trade_exposure"],
            "ar_reconciliation_status": intel["data_quality"]["ar_reconciliation_status"],
            "ap_reconciliation_status": intel["data_quality"]["ap_reconciliation_status"],
        },
        "treasury_summary": {
            "minimum_cash_buffer": tr["minimum_cash_buffer"],
            "minimum_projected_cash": tr["minimum_projected_cash"],
            "minimum_projected_cash_week": tr["minimum_projected_cash_week"],
            "earliest_negative_week": tr["earliest_negative_week"],
            "earliest_buffer_breach_week": tr["earliest_buffer_breach_week"],
            "peak_buffer_gap": tr["peak_buffer_gap"],
        },
        "warnings_summary": {
            "total": len(warn_list),
            "active": len(active_warns),
            "high_or_critical": len(high_crit),
            "top_warnings": active_warns[:5],
        },
        "actions_summary": acts_res["summary"],
        "compliance_summary": comp_res["summary"],
        "disclosure": (
            "Prepared deterministically for internal management and board review (CFO-13). "
            "No AI-generated financial figures. External circulation, approval, certification, "
            "and financial commitments remain exclusively with authorised humans (A4)."
        ),
    }
    pack["markdown"] = render_board_pack_markdown(pack)
    return pack
