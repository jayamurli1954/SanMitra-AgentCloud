"""Phase R2 Slice 11 — CFO-02 Trial Balance, Trading, P&L & Balance Sheet tests."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.cfo.financial_statements import StatementAccountLine, compute_financial_statements


def test_full_financial_statements_trading_pl_and_balanced_bs() -> None:
    # Sales 1000, Other Income 50, COGS 600 -> Gross Profit 400 (40.00%)
    # Indirect Opex 150 -> EBITDA 300; Depr 50 -> EBIT 250; Finance 20 -> Net Profit 230 (23.00%)
    # Assets: Fixed 500 + Current 730 = 1230
    # Equity: Capital 800 + Net Profit 230 = 1030; Liabilities: Loan 120 + Current 80 = 200 -> 1230!
    lines = [
        StatementAccountLine("4001", "Sales Revenue", "income", "sales", Decimal("0"), Decimal("1000")),
        StatementAccountLine("4101", "Interest Income", "income", "other", Decimal("0"), Decimal("50")),
        StatementAccountLine("5001", "Cost of Goods Sold", "expense", "cogs", Decimal("600"), Decimal("0")),
        StatementAccountLine("5101", "Salaries & Rent", "expense", "indirect", Decimal("150"), Decimal("0")),
        StatementAccountLine("5201", "Depreciation", "expense", "depreciation", Decimal("50"), Decimal("0")),
        StatementAccountLine("5301", "Interest Expense", "expense", "finance", Decimal("20"), Decimal("0")),
        StatementAccountLine("1101", "Plant & Equipment", "asset", "fixed", Decimal("500"), Decimal("0")),
        StatementAccountLine("1201", "Cash & Receivables", "asset", "current", Decimal("730"), Decimal("0")),
        StatementAccountLine("3001", "Share Capital", "equity", "capital", Decimal("0"), Decimal("800")),
        StatementAccountLine("2101", "Term Loan", "liability", "loan", Decimal("0"), Decimal("120")),
        StatementAccountLine("2201", "Trade Payables", "liability", "creditor", Decimal("0"), Decimal("80")),
    ]
    res = compute_financial_statements(lines, company_name="Test Co", as_of_date="2026-03-31")
    assert res["statements_available"] is True
    assert res["trial_balance"]["is_balanced"] is True
    assert res["trial_balance"]["total_debits"] == "2050.00"
    assert res["trading_account"]["gross_profit"] == "400.00"
    assert res["trading_account"]["gross_margin_pct"] == "40.00"
    assert res["profit_and_loss"]["ebitda"] == "300.00"
    assert res["profit_and_loss"]["net_profit"] == "230.00"
    assert res["profit_and_loss"]["net_margin_pct"] == "23.00"
    bs = res["balance_sheet"]
    assert bs["total_assets"] == "1230.00"
    assert bs["total_equity_and_liabilities"] == "1230.00"
    assert bs["balance_sheet_difference"] == "0.00"
    assert bs["is_balance_sheet_balanced"] is True


def test_out_of_balance_tb_withholds_trading_pl_and_bs() -> None:
    lines = [
        StatementAccountLine("1001", "Cash", "asset", "cash", Decimal("500"), Decimal("0")),
        StatementAccountLine("3001", "Capital", "equity", "capital", Decimal("0"), Decimal("450")),
    ]
    res = compute_financial_statements(lines)
    assert res["trial_balance"]["is_balanced"] is False
    assert res["trial_balance"]["imbalance"] == "50.00"
    assert res["statements_available"] is False
    assert res["trading_account"] is None
    assert res["profit_and_loss"] is None
    assert res["balance_sheet"] is None


def test_unmapped_account_type_withholds_statements() -> None:
    lines = [
        StatementAccountLine("1001", "Cash", "unknown_type", "cash", Decimal("500"), Decimal("0")),
        StatementAccountLine("3001", "Capital", "equity", "capital", Decimal("0"), Decimal("500")),
    ]
    res = compute_financial_statements(lines)
    assert res["statements_available"] is False
    assert len(res["unmapped_accounts"]) == 1


def test_negative_debit_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        compute_financial_statements([StatementAccountLine("1001", "Cash", "asset", "cash", Decimal("-10"), Decimal("0"))])
