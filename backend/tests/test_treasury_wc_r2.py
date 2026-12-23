"""Phase R2 Slice 2 — CFO-04 (Treasury & Liquidity) & CFO-05 (Working Capital) tests."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.cfo.engine import SnapshotItemInput, UploadSnapshotInput
from app.cfo.treasury_wc import compute_treasury_and_working_capital

AS_OF = date(2026, 12, 14)


def _upload(cash: str = "100000.00") -> UploadSnapshotInput:
    return UploadSnapshotInput(
        workspace_id="00000000-0000-0000-0000-000000000001",
        upload_id="00000000-0000-0000-0000-000000000002",
        version_number=1,
        content_sha256="b" * 64,
        contract_version="1.0.0",
        parser_version="1.0.0",
        company_id="SM-TWC",
        company_name="Treasury Test Co",
        as_of_date=AS_OF,
        financial_year_start=date(2026, 4, 1),
        currency="INR",
        cash_and_bank=Decimal(cash),
        income_fytd=None,
        expense_fytd=None,
        gst_payable=None,
        gst_registration_type=None,
        ar_reconciliation_status="reconciled",
        ap_reconciliation_status="reconciled",
    )


def _item(side: str, party: str, bill: str, due: date | None, amt: str, row: int = 2) -> SnapshotItemInput:
    return SnapshotItemInput(
        side=side,
        party=party,
        bill_no=bill,
        bill_date=AS_OF - timedelta(days=30),
        due_date=due,
        due_date_status="known" if due is not None else "unknown",
        pending_amount=Decimal(amt),
        source_sheet=side.title(),
        source_row=row,
    )


def test_13_week_roll_forward_and_buffer_breach_math() -> None:
    items = [
        # Week 1: opening 100k + AR 20k - AP 150k (overdue 100k + due today 50k) = -30k (negative + buffer breach!)
        _item("payables", "Sup Overdue", "AP-1", AS_OF - timedelta(days=5), "100000.00", 2),
        _item("payables", "Sup Today", "AP-2", AS_OF, "50000.00", 3),
        _item("receivables", "Cust W1", "AR-1", AS_OF + timedelta(days=4), "20000.00", 4),
        # Week 2 (days 8..14): +80k AR -> closing +50k (still below 75k buffer)
        _item("receivables", "Cust W2", "AR-2", AS_OF + timedelta(days=10), "80000.00", 5),
        # Week 5 (days 29..35): +10k AR
        _item("receivables", "Cust 35d", "AR-3", AS_OF + timedelta(days=35), "10000.00", 6),
        # Unknown due date: MUST be excluded from ladder & overdue & 30/60/90!
        _item("payables", "Sup Unk", "AP-U", None, "999999.00", 7),
        _item("receivables", "Cust Unk", "AR-U", None, "555555.00", 8),
    ]
    res = compute_treasury_and_working_capital(
        _upload("100000.00"),
        items,
        evaluation_date=AS_OF,
        minimum_cash_buffer=Decimal("75000.00"),
        utc_today_override=AS_OF,
    )
    tr = res["treasury_cfo04"]
    ladder = tr["rolling_13_week_ladder"]
    assert len(ladder) == 13

    # Continuity invariant across all 13 weeks
    for i in range(12):
        assert ladder[i]["closing_cash"] == ladder[i + 1]["opening_cash"]

    w1 = ladder[0]
    assert w1["opening_cash"] == "100000.00"
    assert w1["scheduled_receivables"] == "20000.00"
    assert w1["confirmed_payables"] == "150000.00"
    assert w1["closing_cash"] == "-30000.00"
    assert w1["is_negative"] is True
    assert w1["buffer_gap"] == "105000.00"

    assert tr["earliest_negative_week"] == 1
    assert tr["earliest_buffer_breach_week"] == 1
    assert tr["minimum_projected_cash"] == "-30000.00"
    assert tr["peak_buffer_gap"] == "105000.00"

    # Unknown due dates strictly separated
    ap_out = tr["outlook_30_60_90"]["payables"]
    ar_out = tr["outlook_30_60_90"]["receivables"]
    assert ap_out["due_date_unknown"] == {"total": "999999.00", "count": 1}
    assert ar_out["due_date_unknown"] == {"total": "555555.00", "count": 1}
    assert ap_out["confirmed_overdue"] == {"total": "100000.00", "count": 1}
    assert ap_out["due_today"] == {"total": "50000.00", "count": 1}

    # Non-overlapping vs cumulative windows
    assert ar_out["non_overlapping_future_bands"]["1_30"]["total"] == "100000.00"
    assert ar_out["non_overlapping_future_bands"]["31_60"]["total"] == "10000.00"
    assert ar_out["cumulative_future_windows"] == {"30d": "100000.00", "60d": "110000.00", "90d": "110000.00"}


def test_working_capital_dso_dpo_dio_ccc_exact_and_missing_safe() -> None:
    items = [
        _item("receivables", "Cust A", "AR-1", AS_OF + timedelta(days=10), "100000.00", 2),
        _item("payables", "Sup A", "AP-1", AS_OF + timedelta(days=15), "50000.00", 3),
    ]
    # All comparators omitted -> DSO/DPO/DIO/CCC must be None, never 0!
    missing = compute_treasury_and_working_capital(_upload(), items, evaluation_date=AS_OF, utc_today_override=AS_OF)
    wc_m = missing["working_capital_cfo05"]
    assert wc_m["dso"]["days"] is None and wc_m["dso"]["available"] is False
    assert wc_m["dpo"]["days"] is None and wc_m["dpo"]["available"] is False
    assert wc_m["dio"]["days"] is None and wc_m["dio"]["available"] is False
    assert wc_m["cash_conversion_cycle_days"] is None
    assert wc_m["inventory_included_in_ntwc"] is False
    assert wc_m["ccc_missing_components"] == ["DSO", "DIO", "DPO"]
    assert wc_m["net_trade_working_capital"] == "50000.00"

    # Full valid comparators (period_days=365)
    # DSO = 100k/1M * 365 = 36.50
    # DPO = 50k/500k * 365 = 36.50
    # DIO = 80k/800k * 365 = 36.50
    # Operating cycle = 73.00, CCC = 36.50
    full = compute_treasury_and_working_capital(
        _upload(),
        items,
        evaluation_date=AS_OF,
        period_days=365,
        annual_credit_sales=Decimal("1000000.00"),
        annual_credit_purchases=Decimal("500000.00"),
        annual_cogs=Decimal("800000.00"),
        inventory_value=Decimal("80000.00"),
        utc_today_override=AS_OF,
    )
    wc = full["working_capital_cfo05"]
    assert wc["dso"]["days"] == "36.50"
    assert wc["dpo"]["days"] == "36.50"
    assert wc["dio"]["days"] == "36.50"
    assert wc["operating_cycle_days"] == "73.00"
    assert wc["cash_conversion_cycle_days"] == "36.50"
    assert wc["inventory_included_in_ntwc"] is True
    assert wc["net_trade_working_capital"] == "130000.00"

    # Zero denominator returns unavailable (None)
    zero_d = compute_treasury_and_working_capital(
        _upload(),
        items,
        evaluation_date=AS_OF,
        annual_credit_sales=Decimal("0.00"),
        utc_today_override=AS_OF,
    )
    assert zero_d["working_capital_cfo05"]["dso"]["days"] is None
    assert zero_d["working_capital_cfo05"]["dso"]["available"] is False


def test_treasury_wc_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="minimum_cash_buffer"):
        compute_treasury_and_working_capital(
            _upload(), [], evaluation_date=AS_OF, minimum_cash_buffer=Decimal("-1.00"), utc_today_override=AS_OF
        )
    with pytest.raises(ValueError, match="period_days"):
        compute_treasury_and_working_capital(
            _upload(), [], evaluation_date=AS_OF, period_days=0, utc_today_override=AS_OF
        )
    with pytest.raises(ValueError, match="current UTC date"):
        compute_treasury_and_working_capital(
            _upload(), [], evaluation_date=AS_OF + timedelta(days=1), utc_today_override=AS_OF
        )
