"""Tests for Slice 12: SnapshotSchemaV1, capability flag separation, and stateless What-If Runway Simulator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import pytest
from pydantic import ValidationError

from app.cfo.planning_performance import simulate_runway
from app.ingestion.schemas import FinancialUploadSummary, SnapshotSchemaV1
from app.onboarding.schemas import OnboardingStatusResponse


def test_snapshot_schema_v1_freezes_contract_and_coerces_decimals() -> None:
    snap = SnapshotSchemaV1(
        source_type="api_sync",
        company_name="ABC Industrial Pvt Ltd",
        as_of_date=date(2026, 12, 15),
        financial_year_start=date(2026, 4, 1),
        cash_and_bank="1250000.50",
        income_fytd=8500000,
        expense_fytd="6200000.25",
        ap_aging=[
            {
                "party": "Micro Vendor LLP",
                "bill_no": "MV-101",
                "bill_date": date(2026, 11, 1),
                "due_date": date(2026, 12, 16),
                "pending_amount": "145000.00",
                "is_msme": True,
            }
        ],
        gst_summary={
            "filing_period": "2026-11",
            "gstr1_taxable_value": "950000.00",
            "gstr2b_itc_available": "120000.00",
            "gst_payable": "51000.00",
        },
    )
    assert snap.schema_version == "v1"
    assert snap.source_type == "api_sync"
    assert snap.cash_and_bank == Decimal("1250000.50")
    assert snap.ap_aging[0].is_msme is True
    assert snap.gst_summary is not None
    assert snap.gst_summary.gst_payable == Decimal("51000.00")

    with pytest.raises(ValidationError):
        SnapshotSchemaV1(
            source_type="unknown_source",  # type: ignore[arg-type]
            company_name="Test",
            as_of_date=date(2026, 12, 15),
            financial_year_start=date(2026, 4, 1),
        )

    with pytest.raises(ValidationError):
        SnapshotSchemaV1(
            company_name="Test",
            as_of_date=date(2026, 12, 15),
            financial_year_start=date(2026, 4, 1),
            cash_and_bank=True,  # type: ignore[arg-type]
        )


def test_capability_flags_default_fail_closed() -> None:
    onboarding = OnboardingStatusResponse(
        stage="ready_for_agent_setup",
        has_active_workspace=True,
        has_entitled_agent=True,
        onboarding_complete=True,
        workspaces=[],
    )
    assert onboarding.cfo_execution_engine_available is False
    assert onboarding.ai_narrative_enabled is False
    assert "ai_narrative_enabled" in FinancialUploadSummary.model_fields
    assert "source_type" in FinancialUploadSummary.model_fields


def test_simulate_runway_finite_and_self_sustaining() -> None:
    finite = simulate_runway(
        current_cash=Decimal("1000000.00"),
        monthly_revenue=Decimal("400000.00"),
        monthly_opex=Decimal("600000.00"),
        overdue_ar=Decimal("500000.00"),
        delta_monthly_opex=Decimal("50000.00"),
        ar_collection_pct=Decimal("40"),
        mom_revenue_growth_pct=Decimal("0"),
        horizon_months=12,
        as_of_date=date(2026, 12, 1),
    )
    assert finite["stateless"] is True
    assert finite["baseline"]["monthly_net_burn"] == "200000.00"
    assert finite["baseline"]["runway_months"] == "5.00"
    # Adjusted cash = 1,000,000 + 40% of 500,000 = 1,200,000; burn = 650,000 - 400,000 = 250,000 => 4.80 months
    assert finite["simulated"]["cash_inflow_boost"] == "200000.00"
    assert finite["simulated"]["starting_cash_adjusted"] == "1200000.00"
    assert finite["simulated"]["month1_net_burn"] == "250000.00"
    assert finite["simulated"]["runway_months"] == "4.80"
    assert finite["simulated"]["runway_status"] == "finite"
    assert finite["simulated"]["zero_cash_date"] is not None
    assert len(finite["simulated"]["schedule"]) == 12

    sustainable = simulate_runway(
        current_cash=Decimal("1000000.00"),
        monthly_revenue=Decimal("800000.00"),
        monthly_opex=Decimal("500000.00"),
        horizon_months=6,
    )
    assert sustainable["baseline"]["runway_months"] is None
    assert sustainable["simulated"]["runway_status"] == "self_sustaining"
    assert sustainable["simulated"]["runway_months"] is None
    assert len(sustainable["simulated"]["schedule"]) == 6


def test_simulate_runway_rejects_extreme_magnitudes() -> None:
    with pytest.raises(ValueError, match="finite amount"):
        simulate_runway(
            current_cash=Decimal("1e30"),
            monthly_revenue=Decimal("1000"),
            monthly_opex=Decimal("2000"),
        )
