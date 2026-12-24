"""Phase R2 Slice 8 — CFO-12 Statutory Compliance Oversight tests."""

from __future__ import annotations

from datetime import date, timedelta

from app.cfo.compliance import compute_compliance_summary


def test_compliance_summary_separates_unknown_due_dates_from_overdue() -> None:
    today = date(2026, 12, 24)
    items = [
        # Overdue open
        {
            "status": "open",
            "due_date": (today - timedelta(days=5)).isoformat(),
            "is_overdue": True,
            "estimated_exposure_amount": "50000.00",
        },
        # Due in 3 days (open)
        {
            "status": "pending_ca_review",
            "due_date": (today + timedelta(days=3)).isoformat(),
            "is_overdue": False,
            "estimated_exposure_amount": "25000.00",
        },
        # Due in 20 days (open)
        {
            "status": "in_preparation",
            "due_date": (today + timedelta(days=20)).isoformat(),
            "is_overdue": False,
            "estimated_exposure_amount": "10000.00",
        },
        # Unknown due date (open) -> MUST NOT count as overdue!
        {
            "status": "open",
            "due_date": None,
            "is_overdue": False,
            "estimated_exposure_amount": "15000.00",
        },
        # Filed & verified -> excluded from open & open exposure!
        {
            "status": "filed_verified",
            "due_date": (today - timedelta(days=10)).isoformat(),
            "is_overdue": False,
            "estimated_exposure_amount": "99999.00",
        },
    ]
    s = compute_compliance_summary(items, today=today)
    assert s["total"] == 5
    assert s["open"] == 4
    assert s["confirmed_overdue"] == 1
    assert s["due_within_7d"] == 1
    assert s["due_within_30d"] == 2
    assert s["due_date_unknown_open"] == 1
    assert s["pending_ca_review"] == 1
    assert s["filed_verified"] == 1
    assert s["open_estimated_exposure"] == "100000.00"
