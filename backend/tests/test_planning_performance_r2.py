"""Phase R2 Slice 3 — CFO-03 (Planning & Budgeting) & CFO-06 (Performance KPIs) tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.cfo.planning_performance import (
    BudgetLineInput,
    compute_budget_variance,
    compute_performance_kpis,
    parse_optional_decimal,
)


def test_budget_variance_direction_aware_and_rolling_forecast() -> None:
    res = compute_budget_variance(
        [
            BudgetLineInput(
                category="Revenue",
                direction="higher_is_better",
                budget_amount=Decimal("100000.00"),
                actual_amount=Decimal("110000.00"),
                remaining_forecast_amount=Decimal("20000.00"),
            ),
            BudgetLineInput(
                category="Rent",
                direction="lower_is_better",
                budget_amount=Decimal("50000.00"),
                actual_amount=Decimal("55000.00"),
                remaining_forecast_amount=Decimal("5000.00"),
            ),
        ]
    )
    rev, exp = res["lines"]
    # Revenue: +10k favourable (+10.00%)
    assert rev["actual_vs_budget"]["favourable_variance"] == "10000.00"
    assert rev["actual_vs_budget"]["variance_pct"] == "10.00"
    assert rev["actual_vs_budget"]["status"] == "favourable"
    assert rev["projected_full_period"] == "130000.00"

    # Expense: actual > budget is ADVERSE (-5k favourable, -10.00%)
    assert exp["actual_vs_budget"]["favourable_variance"] == "-5000.00"
    assert exp["actual_vs_budget"]["variance_pct"] == "-10.00"
    assert exp["actual_vs_budget"]["status"] == "adverse"
    assert exp["projected_full_period"] == "60000.00"

    s = res["summary"]
    assert s["net_surplus_budget"] == "50000.00"
    assert s["net_surplus_actual"] == "55000.00"
    assert s["net_surplus_projected"] == "70000.00"
    assert s["net_variance_vs_budget"]["status"] == "favourable"


def test_zero_budget_denominator_returns_null_pct() -> None:
    res = compute_budget_variance(
        [
            BudgetLineInput(
                category="New Product Line",
                direction="higher_is_better",
                budget_amount=Decimal("0.00"),
                actual_amount=Decimal("12000.00"),
            )
        ]
    )
    v = res["lines"][0]["actual_vs_budget"]
    assert v["variance_pct"] is None
    assert v["status"] == "favourable"
    assert v["variance_pct_reason"] is not None
    assert res["summary"]["net_surplus_projected"] is None


def test_performance_kpis_exact_and_missing_safe() -> None:
    missing = compute_performance_kpis()
    assert missing["kpis"]["gross_margin_pct"]["value"] is None
    assert missing["kpis"]["quick_ratio"]["value"] is None
    assert missing["kpis"]["interest_coverage"]["value"] is None

    full = compute_performance_kpis(
        revenue=Decimal("1000000.00"),
        cogs=Decimal("600000.00"),
        opex=Decimal("200000.00"),
        ebitda=Decimal("250000.00"),
        ebit=Decimal("200000.00"),
        interest_expense=Decimal("50000.00"),
        net_profit=Decimal("150000.00"),
        current_assets=Decimal("500000.00"),
        inventory=Decimal("100000.00"),
        current_liabilities=Decimal("250000.00"),
        total_debt=Decimal("400000.00"),
        total_equity=Decimal("800000.00"),
    )
    k = full["kpis"]
    assert k["gross_profit_amount"] == "400000.00"
    assert k["gross_margin_pct"]["value"] == "40.00"
    assert k["ebitda_margin_pct"]["value"] == "25.00"
    assert k["net_margin_pct"]["value"] == "15.00"
    assert k["operating_expense_ratio_pct"]["value"] == "20.00"
    assert k["current_ratio"]["value"] == "2.00"
    assert k["quick_ratio"]["value"] == "1.60"
    assert k["debt_to_equity"]["value"] == "0.50"
    assert k["interest_coverage"]["value"] == "4.00"


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity", "not-a-number"])
def test_parse_optional_decimal_rejects_nonfinite(bad: str) -> None:
    with pytest.raises(ValueError, match="finite decimal"):
        parse_optional_decimal(bad, field_name="x")
