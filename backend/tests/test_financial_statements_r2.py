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


def test_workbook_security_error_str_returns_message() -> None:
    from app.ingestion.workbook_security import WorkbookSecurityError

    err = WorkbookSecurityError("INVALID_FILE_SIGNATURE", "File signature does not match a valid .xlsx workbook.")
    assert str(err) == "File signature does not match a valid .xlsx workbook."


def test_row_cell_and_cell_str_handle_short_rows_and_limits() -> None:
    from app.cfo.financial_statements import _cell_str, _row_cell

    short_row = ("1001", "Cash", "asset")
    assert _row_cell(short_row, 4) is None
    assert _cell_str(short_row, 5, field_name="subtype", max_len=60) == ""
    with pytest.raises(ValueError, match="character limit"):
        _cell_str(("x" * 41,), 0, field_name="account code", max_len=40)


def test_cfo_planning_has_single_simulate_route() -> None:
    from app.api.v1.cfo_planning import router as planning_router

    simulate_routes = [
        r for r in planning_router.routes if getattr(r, "path", "").endswith("/simulate") and "POST" in getattr(r, "methods", set())
    ]
    assert len(simulate_routes) == 1


def test_financial_statements_upload_uses_isolated_parser_and_execution_roles() -> None:
    import inspect
    from app.api.v1 import cfo_diagnostics
    from app.entitlements.service import EXECUTION_ALLOWED_ROLES

    src = inspect.getsource(cfo_diagnostics.post_financial_statements_upload)
    assert "parse_trial_balance_isolated" in src
    assert "anyio.to_thread.run_sync" in src
    assert "EXECUTION_ALLOWED_ROLES" in src
    assert "load_workbook" not in inspect.getsource(cfo_diagnostics)
    assert "viewer" not in EXECUTION_ALLOWED_ROLES


def test_tax_expense_below_ebit_and_unrecognized_subtypes_reported() -> None:
    lines = [
        StatementAccountLine("4001", "Sales", "income", "sales", Decimal("0"), Decimal("1000")),
        StatementAccountLine("5001", "COGS", "expense", "cogs", Decimal("400"), Decimal("0")),
        StatementAccountLine("5101", "Opex", "expense", "indirect", Decimal("100"), Decimal("0")),
        StatementAccountLine("5201", "Income Tax", "expense", "tax_expense", Decimal("80"), Decimal("0")),
        StatementAccountLine("1201", "Receivables", "asset", "current", Decimal("600"), Decimal("0")),
        StatementAccountLine("1209", "Doubtful Debt Allowance", "asset", "current_contra_asset", Decimal("0"), Decimal("50")),
        StatementAccountLine("1210", "Misc Asset", "asset", "typo_bucket", Decimal("20"), Decimal("0")),
        StatementAccountLine("3001", "Capital", "equity", "capital", Decimal("0"), Decimal("150")),
    ]
    res = compute_financial_statements(lines)
    assert res["statements_available"] is True
    assert res["profit_and_loss"]["ebitda"] == "500.00"
    assert res["profit_and_loss"]["ebit"] == "500.00"
    assert res["profit_and_loss"]["profit_before_tax"] == "500.00"
    assert res["profit_and_loss"]["tax_expense"] == "80.00"
    assert res["profit_and_loss"]["net_profit"] == "420.00"
    assert res["balance_sheet"]["current_assets"] == "570.00"
    assert res["balance_sheet"]["fixed_assets_net"] == "0.00"
    assert res["balance_sheet"]["is_balance_sheet_balanced"] is True
    assert len(res["unrecognized_subtypes"]) == 1
    assert res["unrecognized_subtypes"][0]["subtype"] == "typo_bucket"

