"""Phase R2 Slice 7 — CFO-13 Executive Board Pack renderer tests."""

from __future__ import annotations

from app.cfo.board_pack import BOARD_PACK_VERSION, render_board_pack_markdown


def test_board_pack_markdown_renders_all_sections_safely() -> None:
    sample = {
        "board_pack_version": BOARD_PACK_VERSION,
        "lineage": {
            "company_id": "SM-BP-01",
            "company_name": "Acme *Holdings* #1",
            "as_of_date": "2026-12-14",
            "evaluation_date": "2026-12-14",
            "currency": "INR",
        },
        "executive_summary": {
            "reported_cash_and_bank": "500000.00",
            "receivables_total": "250000.00",
            "receivables_overdue": "50000.00",
            "payables_total": "150000.00",
            "payables_overdue": "20000.00",
            "net_trade_exposure": "100000.00",
            "ar_reconciliation_status": "reconciled",
            "ap_reconciliation_status": "not_independently_reconciled",
        },
        "treasury_summary": {
            "minimum_cash_buffer": "100000.00",
            "minimum_projected_cash": "350000.00",
            "minimum_projected_cash_week": 2,
            "earliest_negative_week": None,
            "peak_buffer_gap": "0.00",
        },
        "warnings_summary": {
            "total": 3,
            "active": 2,
            "high_or_critical": 1,
        },
        "actions_summary": {
            "total": 4,
            "open": 3,
            "overdue": 1,
            "due_date_unknown_open": 1,
            "awaiting_decision": 1,
            "independently_verified": 1,
            "closed": 1,
        },
        "compliance_summary": {
            "total": 3,
            "open": 2,
            "confirmed_overdue": 1,
            "due_date_unknown_open": 1,
            "pending_ca_review": 1,
            "filed_verified": 1,
            "open_estimated_exposure": "75000.00",
        },
        "disclosure": "Human A4 authority retained.",
    }
    md = render_board_pack_markdown(sample)
    assert "# Executive Board Pack" in md
    assert "## 1. Snapshot Financial Position" in md
    assert "## 2. 13-Week Liquidity Outlook (CFO-04)" in md
    assert "## 3. Early-Warning Signals (CFO-17)" in md
    assert "## 4. Management Action Tracker (CFO-18)" in md
    assert "## 5. Statutory Compliance Oversight (CFO-12)" in md
    assert "## 6. Governance & Authority Disclosure" in md
    assert "Due Date Unknown: 1" in md
    assert "not_independently_reconciled" in md
    assert "Human A4 authority retained." in md
    # Ensure Markdown special chars in company_name are escaped
    assert "\\*Holdings\\*" in md
