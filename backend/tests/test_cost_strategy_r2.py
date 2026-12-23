"""Phase R2 Slice 4 — CFO-07 (CVP & Break-Even) & CFO-08 (Make-or-Buy) tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.cfo.cost_strategy import compute_cvp_analysis, compute_make_or_buy


def test_cvp_exact_break_even_and_margin_of_safety() -> None:
    res = compute_cvp_analysis(
        selling_price_per_unit=Decimal("100.00"),
        variable_cost_per_unit=Decimal("60.00"),
        fixed_costs=Decimal("200000.00"),
        units_sold=Decimal("6250"),
    )
    assert res["unit_economics"]["unit_contribution_margin"] == "40.00"
    assert res["unit_economics"]["contribution_margin_ratio_pct"] == "40.00"
    assert res["break_even"]["break_even_units_ceiling"] == 5000
    assert res["break_even"]["break_even_revenue"] == "500000.00"
    act = res["actual_volume_summary"]
    assert act is not None
    assert act["total_revenue"] == "625000.00"
    assert act["operating_profit"] == "50000.00"
    assert act["margin_of_safety_units"] == "1250.00"
    assert act["margin_of_safety_pct"] == "20.00"


def test_cvp_non_positive_contribution_returns_null_break_even() -> None:
    res = compute_cvp_analysis(
        selling_price_per_unit=Decimal("50.00"),
        variable_cost_per_unit=Decimal("55.00"),
        fixed_costs=Decimal("10000.00"),
    )
    assert res["unit_economics"]["unit_contribution_margin"] == "-5.00"
    assert res["break_even"]["break_even_units_ceiling"] is None
    assert res["break_even"]["break_even_revenue"] is None
    assert res["break_even"]["reason"] is not None


def test_make_or_buy_exact_comparison_and_indifference() -> None:
    # Make = 50k + 40*1000 + 10k opp = 100,000
    # Buy = 20k setup + 70*1000 + (50k - 30k unavoidable) = 110,000 -> MAKE favored by 10,000
    # Crossover: (30k + 10k - 20k) / (70 - 40) = 20000 / 30 = 666.67 units
    res = compute_make_or_buy(
        volume_units=Decimal("1000"),
        make_fixed_cost=Decimal("50000.00"),
        make_variable_cost_per_unit=Decimal("40.00"),
        buy_unit_price=Decimal("70.00"),
        make_opportunity_cost=Decimal("10000.00"),
        buy_fixed_setup_cost=Decimal("20000.00"),
        avoidable_fixed_cost=Decimal("30000.00"),
    )
    assert res["make_option"]["total_cost"] == "100000.00"
    assert res["buy_option"]["total_cost"] == "110000.00"
    assert res["comparison"]["indicated_option"] == "make"
    assert res["comparison"]["net_advantage_amount"] == "10000.00"
    assert res["comparison"]["indifference_volume_units"] == "666.67"


def test_make_or_buy_validation_errors() -> None:
    with pytest.raises(ValueError, match="volume_units must be positive"):
        compute_make_or_buy(
            volume_units=Decimal("0"),
            make_fixed_cost=Decimal("100"),
            make_variable_cost_per_unit=Decimal("10"),
            buy_unit_price=Decimal("20"),
        )
    with pytest.raises(ValueError, match="avoidable_fixed_cost cannot exceed"):
        compute_make_or_buy(
            volume_units=Decimal("10"),
            make_fixed_cost=Decimal("100"),
            make_variable_cost_per_unit=Decimal("10"),
            buy_unit_price=Decimal("20"),
            avoidable_fixed_cost=Decimal("150"),
        )
