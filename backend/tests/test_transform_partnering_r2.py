"""Phase R2 Slice 9 — CFO-14 (Process Transformation ROI) & CFO-15 (Business Partnering) tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.cfo.transform_partnering import (
    PartneringMetricInput,
    compute_partnering_scorecard,
    compute_transformation_roi,
)


def test_transformation_roi_exact_and_capacity_disclosure() -> None:
    # Close: 12 -> 6 = 6 days (50.00%)
    # Capacity value: 40h * 1000 = 40,000; net after 10,000 recurring = 30,000
    # Payback: 120,000 / 30,000 = 4.00 months
    res = compute_transformation_roi(
        baseline_close_days=Decimal("12"),
        target_close_days=Decimal("6"),
        manual_hours_per_month=Decimal("100"),
        automation_hours_saved_per_month=Decimal("40"),
        hourly_rate=Decimal("1000"),
        implementation_cost=Decimal("120000"),
        recurring_monthly_cost=Decimal("10000"),
    )
    assert res["close_cycle"]["reduction_days"] == "6.00"
    assert res["close_cycle"]["reduction_pct"] == "50.00"
    assert res["capacity_and_roi"]["estimated_monthly_capacity_value"] == "40000.00"
    assert res["capacity_and_roi"]["net_monthly_estimated_value"] == "30000.00"
    assert res["capacity_and_roi"]["estimated_payback_months"] == "4.00"
    assert "NOT realised payroll cash savings" in res["disclosure"]


def test_transformation_rejects_excess_hours_saved() -> None:
    with pytest.raises(ValueError, match="cannot exceed manual_hours_per_month"):
        compute_transformation_roi(
            manual_hours_per_month=Decimal("10"),
            automation_hours_saved_per_month=Decimal("20"),
        )


def test_partnering_scorecard_direction_aware() -> None:
    res = compute_partnering_scorecard(
        [
            PartneringMetricInput(
                department="Sales",
                metric_name="Bookings",
                direction="higher_is_better",
                target_value=Decimal("100"),
                actual_value=Decimal("120"),
            ),
            PartneringMetricInput(
                department="Procurement",
                metric_name="Unit Cost",
                direction="lower_is_better",
                target_value=Decimal("50"),
                actual_value=Decimal("45"),
            ),
            PartneringMetricInput(
                department="HR",
                metric_name="Attritions",
                direction="lower_is_better",
                target_value=Decimal("5"),
                actual_value=Decimal("5"),
            ),
        ]
    )
    assert res["summary"] == {"total": 3, "favourable": 2, "adverse": 0, "on_target": 1}
    assert res["metrics"][0]["variance_pct"] == "20.00"
    assert res["metrics"][1]["favourable_variance"] == "5.00"
    assert res["metrics"][1]["variance_pct"] == "10.00"
