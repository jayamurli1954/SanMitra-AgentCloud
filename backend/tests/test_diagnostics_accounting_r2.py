"""Phase R2 Slice 10 — CFO-01 (Diagnostic Readiness) & CFO-02 (Accounting Oversight) tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.cfo.diagnostics_accounting import (
    DatasetReadinessInput,
    TrialBalanceLineInput,
    check_trial_balance_integrity,
    evaluate_diagnostic_readiness,
    reconcile_bank_to_book,
)


def test_readiness_worst_case_never_averages_away_blocker() -> None:
    res = evaluate_diagnostic_readiness(
        company_name="SanMitra Test Co",
        diagnostic_depth="comprehensive",
        datasets=[
            DatasetReadinessInput("Sales", has_source_evidence=True, reconciled=True, is_fresh=True),
            DatasetReadinessInput("Cash", has_source_evidence=True, reconciled=False, is_fresh=True),
            DatasetReadinessInput("Statutory", has_source_evidence=True, reconciled=True, is_fresh=True, has_critical_blocker=True),
        ],
    )
    assert res["overall_readiness"] == "blocked"
    assert res["counts"] == {"verified": 1, "conditional": 1, "incomplete": 0, "blocked": 1}


def test_trial_balance_balanced_and_continuity_mismatch() -> None:
    ok = check_trial_balance_integrity(
        [
            TrialBalanceLineInput("1001", "Cash", Decimal("500.00"), Decimal("0.00"), "asset", Decimal("400.00"), Decimal("400.00")),
            TrialBalanceLineInput("2001", "Equity", Decimal("0.00"), Decimal("500.00"), "equity", Decimal("-400.00"), Decimal("-400.00")),
        ]
    )
    assert ok["status"] == "balanced"
    assert ok["is_balanced"] is True
    assert ok["imbalance"] == "0.00"
    assert ok["unmapped_account_count"] == 0

    cont = check_trial_balance_integrity(
        [
            TrialBalanceLineInput("1001", "Cash", Decimal("500.00"), Decimal("0.00"), None, Decimal("400.00"), Decimal("410.00")),
            TrialBalanceLineInput("2001", "Equity", Decimal("0.00"), Decimal("500.00"), "equity"),
        ]
    )
    assert cont["is_balanced"] is True
    assert cont["status"] == "continuity_mismatch"
    assert cont["opening_continuity_mismatch_count"] == 1
    assert cont["unmapped_account_count"] == 1


def test_trial_balance_out_of_balance_detected() -> None:
    res = check_trial_balance_integrity(
        [
            TrialBalanceLineInput("1001", "Cash", Decimal("500.00"), Decimal("0.00")),
            TrialBalanceLineInput("2001", "Equity", Decimal("0.00"), Decimal("480.00")),
        ]
    )
    assert res["is_balanced"] is False
    assert res["status"] == "out_of_balance"
    assert res["imbalance"] == "20.00"


def test_bank_to_book_reconciliation_bridge_exact_and_unreconciled() -> None:
    # Bank 520 + DIT 30 - Unpresented 50 = 500; Book 505 - Charges 10 + Credits 5 = 500 -> reconciled!
    ok = reconcile_bank_to_book(
        book_balance=Decimal("505.00"),
        bank_statement_balance=Decimal("520.00"),
        deposits_in_transit=Decimal("30.00"),
        unpresented_cheques=Decimal("50.00"),
        bank_charges_unrecorded=Decimal("10.00"),
        direct_credits_unrecorded=Decimal("5.00"),
    )
    assert ok["is_reconciled"] is True
    assert ok["adjusted_bank_balance"] == "500.00"
    assert ok["adjusted_book_balance"] == "500.00"
    assert ok["unexplained_difference"] == "0.00"

    bad = reconcile_bank_to_book(
        book_balance=Decimal("500.00"),
        bank_statement_balance=Decimal("490.00"),
    )
    assert bad["is_reconciled"] is False
    assert bad["status"] == "unreconciled_difference"
    assert bad["unexplained_difference"] == "-10.00"


def test_trial_balance_rejects_negative_debit() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        check_trial_balance_integrity([TrialBalanceLineInput("1001", "Cash", Decimal("-1"), Decimal("0"))])
