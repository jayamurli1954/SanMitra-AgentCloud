"""Phase R2 Slice 5 — CFO-09 (CapEx Appraisal) & CFO-10 (Corporate Finance) tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.cfo.capex_corpfina import (
    compute_capex_appraisal,
    compute_corporate_finance_summary,
)


def test_capex_npv_pi_payback_and_irr_exact() -> None:
    # Outlay 1000, rate 10%, inflows [500, 500, 500]
    # PV = 500/1.1 + 500/1.21 + 500/1.331 = 454.545 + 413.223 + 375.657 = 1243.43
    # NPV = 243.43, PI = 1.24, Simple payback = 2.00, IRR ≈ 23.38%
    res = compute_capex_appraisal(
        initial_outlay=Decimal("1000.00"),
        discount_rate_pct=Decimal("10.00"),
        cash_flows=[Decimal("500.00"), Decimal("500.00"), Decimal("500.00")],
    )
    m = res["metrics"]
    assert m["npv"] == "243.43"
    assert m["profitability_index"] == "1.24"
    assert m["simple_payback_periods"] == "2.00"
    assert m["irr_pct"] == "23.38"
    assert m["is_npv_positive"] is True
    assert len(res["schedule"]) == 3


def test_capex_multiple_sign_changes_withholds_irr() -> None:
    res = compute_capex_appraisal(
        initial_outlay=Decimal("1000.00"),
        discount_rate_pct=Decimal("10.00"),
        cash_flows=[Decimal("2000.00"), Decimal("-1500.00"), Decimal("500.00")],
    )
    assert res["metrics"]["irr_pct"] is None
    assert "Multiple sign changes" in (res["metrics"]["irr_reason"] or "")


def test_corporate_finance_dscr_wacc_and_headroom() -> None:
    # DSCR = 150k / (80k + 20k) = 1.50
    # WACC = 0.6 * 12 + 0.4 * 10 * (1 - 0.25) = 7.2 + 3.0 = 10.20%
    # Headroom = 500k - 350k = 150k
    res = compute_corporate_finance_summary(
        cash_available_for_debt_service=Decimal("150000.00"),
        principal_due=Decimal("80000.00"),
        interest_due=Decimal("20000.00"),
        equity_value=Decimal("600000.00"),
        debt_value=Decimal("400000.00"),
        cost_of_equity_pct=Decimal("12.00"),
        pre_tax_cost_of_debt_pct=Decimal("10.00"),
        effective_tax_rate_pct=Decimal("25.00"),
        committed_facility_limit=Decimal("500000.00"),
        drawn_amount=Decimal("350000.00"),
    )
    assert res["debt_service"]["dscr"] == "1.50"
    assert res["debt_service"]["total_debt_service"] == "100000.00"
    assert res["wacc"]["wacc_pct"] == "10.20"
    assert res["facility_headroom"]["undrawn_headroom"] == "150000.00"
    assert res["facility_headroom"]["overdrawn_by"] == "0.00"


def test_corporate_finance_missing_tax_rate_withholds_wacc() -> None:
    res = compute_corporate_finance_summary(
        equity_value=Decimal("600000.00"),
        debt_value=Decimal("400000.00"),
        cost_of_equity_pct=Decimal("12.00"),
        pre_tax_cost_of_debt_pct=Decimal("10.00"),
    )
    assert res["wacc"]["wacc_pct"] is None
    assert "effective_tax_rate_pct" in res["wacc"]["missing_inputs"]


def test_corporate_finance_invalid_tax_rate_raises() -> None:
    with pytest.raises(ValueError, match="effective_tax_rate_pct"):
        compute_corporate_finance_summary(effective_tax_rate_pct=Decimal("110.00"))
