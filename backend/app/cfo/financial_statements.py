"""Pure deterministic CFO-02 Financial Statements engine (Trial Balance, Trading, P&L, Balance Sheet).

Adheres strictly to approved Phase R1A GP-01..GP-15 controls:
- Read-only deterministic Decimal arithmetic; never invents balancing plugs or adjustments.
- If Trial Balance debits != credits or any line has an invalid/missing account_type,
  Trading, P&L, and Balance Sheet are strictly withheld (available=False) with an explicit reason.
- Verifies fundamental accounting equation: Assets == Equity (incl. Net Profit) + Liabilities.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from typing import Any

from app.cfo.formatting import dec2

FINANCIAL_STATEMENTS_VERSION = "1.0.0"

_ZERO = Decimal("0.00")
_ONE_HUNDRED = Decimal("100")
_VALID_TYPES = frozenset({"asset", "liability", "equity", "income", "expense"})


@dataclass(frozen=True)
class StatementAccountLine:
    account_code: str
    account_name: str
    account_type: str
    subtype: str
    debit: Decimal
    credit: Decimal


def compute_financial_statements(
    lines: list[StatementAccountLine],
    *,
    company_name: str = "Entity",
    as_of_date: str | None = None,
    currency: str = "INR",
) -> dict[str, Any]:
    if not lines:
        raise ValueError("At least one trial balance account line is required.")

    total_debits = _ZERO
    total_credits = _ZERO
    unmapped: list[dict[str, str]] = []
    tb_rows: list[dict[str, Any]] = []

    for ln in lines:
        if not ln.account_code.strip() or not ln.account_name.strip():
            raise ValueError("account_code and account_name are required.")
        if not ln.debit.is_finite() or not ln.credit.is_finite():
            raise ValueError("Debit and credit amounts must be finite decimals.")
        if ln.debit < _ZERO or ln.credit < _ZERO:
            raise ValueError("Debit and credit amounts must be non-negative.")

        total_debits += ln.debit
        total_credits += ln.credit
        atype = (ln.account_type or "").strip().lower()
        sub = (ln.subtype or "").strip().lower()

        if atype not in _VALID_TYPES:
            unmapped.append({"account_code": ln.account_code.strip(), "account_name": ln.account_name.strip(), "account_type": atype})

        tb_rows.append(
            {
                "account_code": ln.account_code.strip(),
                "account_name": ln.account_name.strip(),
                "account_type": atype,
                "subtype": sub,
                "debit": dec2(ln.debit),
                "credit": dec2(ln.credit),
            }
        )

    imbalance = total_debits - total_credits
    is_balanced = imbalance == _ZERO

    if not is_balanced or unmapped:
        reasons = []
        if not is_balanced:
            reasons.append(f"Trial balance is out of balance by {dec2(imbalance)} {currency}.")
        if unmapped:
            reasons.append(f"{len(unmapped)} account(s) lack a valid account_type (asset/liability/equity/income/expense).")
        return {
            "engine_version": FINANCIAL_STATEMENTS_VERSION,
            "company_name": company_name,
            "as_of_date": as_of_date,
            "currency": currency,
            "trial_balance": {
                "is_balanced": is_balanced,
                "total_debits": dec2(total_debits),
                "total_credits": dec2(total_credits),
                "imbalance": dec2(imbalance),
                "line_count": len(tb_rows),
                "lines": tb_rows,
            },
            "statements_available": False,
            "withheld_reason": " ".join(reasons),
            "unmapped_accounts": unmapped,
            "trading_account": None,
            "profit_and_loss": None,
            "balance_sheet": None,
            "disclosure": (
                "Trading, P&L, and Balance Sheet are strictly withheld when the Trial Balance is out of balance "
                "or contains unmapped account types (CFO-02 / GP-02)."
            ),
        }

    # Natural-sign accumulators:
    # - Income: credit - debit
    # - Expense: debit - credit
    # - Asset: debit - credit
    # - Liability & Equity: credit - debit
    sales_rev = _ZERO
    other_income = _ZERO
    cogs_direct = _ZERO
    indirect_opex = _ZERO
    finance_costs = _ZERO
    depreciation = _ZERO

    fixed_assets = _ZERO
    current_assets = _ZERO
    capital_and_reserves = _ZERO
    non_current_liabilities = _ZERO
    current_liabilities = _ZERO

    for ln in lines:
        atype = ln.account_type.strip().lower()
        sub = (ln.subtype or "").strip().lower()
        if atype == "income":
            net = ln.credit - ln.debit
            if sub == "other":
                other_income += net
            else:
                sales_rev += net
        elif atype == "expense":
            net = ln.debit - ln.credit
            if sub in ("cogs", "direct", "purchases"):
                cogs_direct += net
            elif sub == "finance":
                finance_costs += net
            elif sub == "depreciation":
                depreciation += net
            else:
                indirect_opex += net
        elif atype == "asset":
            net = ln.debit - ln.credit
            if sub in ("fixed", "contra_asset", "non_current"):
                fixed_assets += net
            else:
                current_assets += net
        elif atype == "equity":
            capital_and_reserves += ln.credit - ln.debit
        elif atype == "liability":
            net = ln.credit - ln.debit
            if sub in ("loan", "non_current"):
                non_current_liabilities += net
            else:
                current_liabilities += net

    gross_profit = sales_rev - cogs_direct
    ebitda = gross_profit + other_income - indirect_opex
    ebit = ebitda - depreciation
    net_profit = ebit - finance_costs

    with localcontext() as ctx:
        ctx.prec = 28
        gross_margin_pct = dec2((gross_profit / sales_rev) * _ONE_HUNDRED) if sales_rev > _ZERO else None
        net_margin_pct = dec2((net_profit / sales_rev) * _ONE_HUNDRED) if sales_rev > _ZERO else None

    total_assets = fixed_assets + current_assets
    total_equity = capital_and_reserves + net_profit
    total_liabilities = non_current_liabilities + current_liabilities
    total_eq_liab = total_equity + total_liabilities
    bs_diff = total_assets - total_eq_liab

    return {
        "engine_version": FINANCIAL_STATEMENTS_VERSION,
        "company_name": company_name,
        "as_of_date": as_of_date,
        "currency": currency,
        "trial_balance": {
            "is_balanced": True,
            "total_debits": dec2(total_debits),
            "total_credits": dec2(total_credits),
            "imbalance": dec2(_ZERO),
            "line_count": len(tb_rows),
            "lines": tb_rows,
        },
        "statements_available": True,
        "withheld_reason": None,
        "unmapped_accounts": [],
        "trading_account": {
            "sales_revenue": dec2(sales_rev),
            "cogs_and_direct_expenses": dec2(cogs_direct),
            "gross_profit": dec2(gross_profit),
            "gross_margin_pct": gross_margin_pct,
        },
        "profit_and_loss": {
            "gross_profit": dec2(gross_profit),
            "other_income": dec2(other_income),
            "indirect_operating_expenses": dec2(indirect_opex),
            "ebitda": dec2(ebitda),
            "depreciation": dec2(depreciation),
            "ebit": dec2(ebit),
            "finance_costs": dec2(finance_costs),
            "net_profit": dec2(net_profit),
            "net_margin_pct": net_margin_pct,
        },
        "balance_sheet": {
            "fixed_assets_net": dec2(fixed_assets),
            "current_assets": dec2(current_assets),
            "total_assets": dec2(total_assets),
            "capital_and_reserves": dec2(capital_and_reserves),
            "current_period_net_profit": dec2(net_profit),
            "total_equity": dec2(total_equity),
            "non_current_liabilities": dec2(non_current_liabilities),
            "current_liabilities": dec2(current_liabilities),
            "total_liabilities": dec2(total_liabilities),
            "total_equity_and_liabilities": dec2(total_eq_liab),
            "balance_sheet_difference": dec2(bs_diff),
            "is_balance_sheet_balanced": bs_diff == _ZERO,
        },
        "disclosure": (
            "Prepared deterministically from balanced Trial Balance lines (CFO-02). "
            "Management accounts only; statutory presentation, tax adjustments, and audit assurance require qualified human review (A4)."
        ),
    }
