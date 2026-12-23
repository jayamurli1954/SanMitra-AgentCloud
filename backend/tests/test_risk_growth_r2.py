"""Phase R2 Slice 6 — CFO-11 (HHI & Expected Loss) & CFO-16 (Growth & Enterprise Value) tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.cfo.risk_growth import (
    ExposureItem,
    LossScenario,
    compute_concentration_hhi,
    compute_expected_loss,
    compute_growth_and_value,
)


def test_hhi_exact_unit_and_10000_scales() -> None:
    # Shares: 0.5, 0.3, 0.2 -> HHI = 0.25 + 0.09 + 0.04 = 0.3800 (3800.00)
    res = compute_concentration_hhi(
        [
            ExposureItem(counterparty="Alpha", amount=Decimal("500")),
            ExposureItem(counterparty="Beta", amount=Decimal("300")),
            ExposureItem(counterparty="Gamma", amount=Decimal("200")),
        ]
    )
    assert res["total_eligible_exposure"] == "1000.00"
    assert res["hhi_unit"] == "0.3800"
    assert res["hhi_10000"] == "3800.00"
    assert res["shares"][0]["share_pct"] == "50.00"


def test_expected_loss_requires_probabilities_sum_to_one() -> None:
    # Invalid sum (0.8 != 1.0) -> withheld!
    bad = compute_expected_loss(
        [
            LossScenario(scenario="Base", probability=Decimal("0.6"), loss_amount=Decimal("0")),
            LossScenario(scenario="Stress", probability=Decimal("0.2"), loss_amount=Decimal("100000")),
        ]
    )
    assert bad["available"] is False
    assert bad["expected_loss"] is None

    # Valid sum (1.0) -> 0.7*0 + 0.2*50k + 0.1*200k = 30k
    good = compute_expected_loss(
        [
            LossScenario(scenario="Base", probability=Decimal("0.7"), loss_amount=Decimal("0")),
            LossScenario(scenario="Moderate", probability=Decimal("0.2"), loss_amount=Decimal("50000")),
            LossScenario(scenario="Severe", probability=Decimal("0.1"), loss_amount=Decimal("200000")),
        ]
    )
    assert good["available"] is True
    assert good["expected_loss"] == "30000.00"
    assert good["worst_case_loss"] == "200000.00"


def test_growth_and_indicative_valuation_exact() -> None:
    # Rev growth = (1200-1000)/1000 = 20.00%
    # EBITDA margin = 240/1200 = 20.00% -> growth+margin = 40.00%
    # ROIC = 150/1000 = 15.00%
    # Econ profit = 150 - (1000*0.10) = 50.00
    # EV = 240 * 8 = 1920.00, Equity = 1920 - 200 = 1720.00
    res = compute_growth_and_value(
        prior_revenue=Decimal("1000"),
        current_revenue=Decimal("1200"),
        ebitda=Decimal("240"),
        nopat=Decimal("150"),
        invested_capital=Decimal("1000"),
        wacc_pct=Decimal("10"),
        ev_ebitda_multiple=Decimal("8"),
        net_debt=Decimal("200"),
    )
    gm = res["growth_metrics"]
    iv = res["indicative_valuation"]
    assert gm["revenue_growth_pct"] == "20.00"
    assert gm["ebitda_margin_pct"] == "20.00"
    assert gm["growth_plus_margin_pct"] == "40.00"
    assert gm["roic_pct"] == "15.00"
    assert gm["economic_profit"] == "50.00"
    assert iv["indicative_enterprise_value"] == "1920.00"
    assert iv["indicative_equity_value"] == "1720.00"


def test_expected_loss_rejects_out_of_range_probability() -> None:
    with pytest.raises(ValueError, match="\\[0, 1\\]"):
        compute_expected_loss([LossScenario(scenario="Bad", probability=Decimal("1.5"), loss_amount=Decimal("100"))])
