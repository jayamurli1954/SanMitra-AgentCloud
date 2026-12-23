"""Pure deterministic CFO-03 (Planning & Budgeting) & CFO-06 (Performance KPIs) engine.

Adheres strictly to approved Phase R1A GP-01..GP-15 controls:
- Deterministic Decimal arithmetic; unrounded intermediates, 2-dp presentation.
- Direction-aware variance (higher_is_better vs lower_is_better) per CFO-18/CFO-03 rules.
- Zero or missing denominators always return None with an explicit reason (never 0 or fake %).
- Missing remaining forecast is never invented; full-year projected values require explicit inputs.
- Missing inventory is never assumed to be zero in Quick Ratio (CFO-06).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from app.cfo.formatting import dec2

PLANNING_PERFORMANCE_ENGINE_VERSION = "1.0.0"

_ZERO = Decimal("0.00")
_ONE_HUNDRED = Decimal("100")


def parse_optional_decimal(raw: str | Decimal | None, *, field_name: str) -> Decimal | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    try:
        val = raw if isinstance(raw, Decimal) else Decimal(str(raw).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field_name} must be a finite decimal value.") from None
    if not val.is_finite():
        raise ValueError(f"{field_name} must be a finite decimal value.")
    return val


@dataclass(frozen=True)
class BudgetLineInput:
    category: str
    direction: str  # 'higher_is_better' | 'lower_is_better'
    budget_amount: Decimal
    actual_amount: Decimal
    remaining_forecast_amount: Decimal | None = None
    period_label: str = "FYTD"


def _variance_block(
    *,
    budget: Decimal,
    actual: Decimal,
    direction: str,
) -> dict[str, Any]:
    raw_var = actual - budget
    fav_var = raw_var if direction == "higher_is_better" else (budget - actual)
    if fav_var > _ZERO:
        status = "favourable"
    elif fav_var < _ZERO:
        status = "adverse"
    else:
        status = "on_target"

    if budget == _ZERO:
        pct = None
        pct_reason = "Zero budget denominator; percentage variance unavailable."
    else:
        pct_raw = (fav_var / abs(budget)) * _ONE_HUNDRED
        pct = dec2(pct_raw)
        pct_reason = None

    return {
        "raw_variance": dec2(raw_var),
        "favourable_variance": dec2(fav_var),
        "variance_pct": pct,
        "variance_pct_reason": pct_reason,
        "status": status,
    }


def compute_budget_variance(lines: list[BudgetLineInput], *, currency: str = "INR") -> dict[str, Any]:
    if not lines:
        raise ValueError("At least one budget line is required.")

    results: list[dict[str, Any]] = []
    rev_budget = _ZERO
    rev_actual = _ZERO
    rev_proj = _ZERO
    rev_all_have_forecast = True
    rev_count = 0

    exp_budget = _ZERO
    exp_actual = _ZERO
    exp_proj = _ZERO
    exp_all_have_forecast = True
    exp_count = 0

    for line in lines:
        if not line.category.strip():
            raise ValueError("Budget line category cannot be empty.")
        if line.direction not in ("higher_is_better", "lower_is_better"):
            raise ValueError(f"Invalid direction '{line.direction}' for category '{line.category}'.")
        if not line.budget_amount.is_finite() or not line.actual_amount.is_finite():
            raise ValueError("Budget and actual amounts must be finite decimals.")
        if line.remaining_forecast_amount is not None and not line.remaining_forecast_amount.is_finite():
            raise ValueError("Remaining forecast amount must be finite.")

        actual_var = _variance_block(
            budget=line.budget_amount,
            actual=line.actual_amount,
            direction=line.direction,
        )

        projected_full: Decimal | None = None
        projected_var: dict[str, Any] | None = None
        if line.remaining_forecast_amount is not None:
            projected_full = line.actual_amount + line.remaining_forecast_amount
            projected_var = _variance_block(
                budget=line.budget_amount,
                actual=projected_full,
                direction=line.direction,
            )

        if line.direction == "higher_is_better":
            rev_count += 1
            rev_budget += line.budget_amount
            rev_actual += line.actual_amount
            if projected_full is not None:
                rev_proj += projected_full
            else:
                rev_all_have_forecast = False
        else:
            exp_count += 1
            exp_budget += line.budget_amount
            exp_actual += line.actual_amount
            if projected_full is not None:
                exp_proj += projected_full
            else:
                exp_all_have_forecast = False

        results.append(
            {
                "category": line.category.strip(),
                "period_label": line.period_label.strip() or "FYTD",
                "direction": line.direction,
                "budget_amount": dec2(line.budget_amount),
                "actual_amount": dec2(line.actual_amount),
                "remaining_forecast_amount": (
                    dec2(line.remaining_forecast_amount) if line.remaining_forecast_amount is not None else None
                ),
                "projected_full_period": dec2(projected_full) if projected_full is not None else None,
                "actual_vs_budget": actual_var,
                "projected_vs_budget": projected_var,
            }
        )

    net_budget = rev_budget - exp_budget
    net_actual = rev_actual - exp_actual
    all_proj_ok = (rev_count == 0 or rev_all_have_forecast) and (exp_count == 0 or exp_all_have_forecast)
    net_proj = (rev_proj - exp_proj) if (all_proj_ok and (rev_count > 0 or exp_count > 0)) else None

    return {
        "engine_version": PLANNING_PERFORMANCE_ENGINE_VERSION,
        "currency": currency,
        "lines": results,
        "summary": {
            "revenue_budget": dec2(rev_budget),
            "revenue_actual": dec2(rev_actual),
            "revenue_projected": dec2(rev_proj) if (rev_count > 0 and rev_all_have_forecast) else None,
            "expense_budget": dec2(exp_budget),
            "expense_actual": dec2(exp_actual),
            "expense_projected": dec2(exp_proj) if (exp_count > 0 and exp_all_have_forecast) else None,
            "net_surplus_budget": dec2(net_budget),
            "net_surplus_actual": dec2(net_actual),
            "net_surplus_projected": dec2(net_proj) if net_proj is not None else None,
            "net_variance_vs_budget": _variance_block(
                budget=net_budget,
                actual=net_actual,
                direction="higher_is_better",
            ),
        },
        "disclosure": (
            "Favourable variance equals (actual - budget) for higher_is_better lines and "
            "(budget - actual) for lower_is_better lines. Percentage variance is withheld when "
            "the budget denominator is zero. Full-period projections require explicit remaining forecasts."
        ),
    }


def _safe_ratio_pct(num: Decimal | None, den: Decimal | None, num_label: str, den_label: str) -> dict[str, Any]:
    if num is None:
        return {"value": None, "unit": "%", "available": False, "reason": f"{num_label} not supplied."}
    if den is None:
        return {"value": None, "unit": "%", "available": False, "reason": f"{den_label} not supplied."}
    if den <= _ZERO:
        return {"value": None, "unit": "%", "available": False, "reason": f"{den_label} must be positive."}
    return {
        "value": dec2((num / den) * _ONE_HUNDRED),
        "unit": "%",
        "available": True,
        "reason": None,
    }


def _safe_multiple(num: Decimal | None, den: Decimal | None, num_label: str, den_label: str) -> dict[str, Any]:
    if num is None:
        return {"value": None, "unit": "x", "available": False, "reason": f"{num_label} not supplied."}
    if den is None:
        return {"value": None, "unit": "x", "available": False, "reason": f"{den_label} not supplied."}
    if den <= _ZERO:
        return {"value": None, "unit": "x", "available": False, "reason": f"{den_label} must be positive."}
    return {
        "value": dec2(num / den),
        "unit": "x",
        "available": True,
        "reason": None,
    }


def compute_performance_kpis(
    *,
    revenue: Decimal | None = None,
    cogs: Decimal | None = None,
    opex: Decimal | None = None,
    ebitda: Decimal | None = None,
    ebit: Decimal | None = None,
    interest_expense: Decimal | None = None,
    net_profit: Decimal | None = None,
    current_assets: Decimal | None = None,
    inventory: Decimal | None = None,
    current_liabilities: Decimal | None = None,
    total_debt: Decimal | None = None,
    total_equity: Decimal | None = None,
    currency: str = "INR",
) -> dict[str, Any]:
    gross_profit = (revenue - cogs) if (revenue is not None and cogs is not None) else None
    quick_assets = (current_assets - inventory) if (current_assets is not None and inventory is not None) else None

    return {
        "engine_version": PLANNING_PERFORMANCE_ENGINE_VERSION,
        "currency": currency,
        "kpis": {
            "gross_profit_amount": dec2(gross_profit) if gross_profit is not None else None,
            "gross_margin_pct": _safe_ratio_pct(gross_profit, revenue, "Gross profit (revenue - COGS)", "Revenue"),
            "ebitda_margin_pct": _safe_ratio_pct(ebitda, revenue, "EBITDA", "Revenue"),
            "net_margin_pct": _safe_ratio_pct(net_profit, revenue, "Net profit", "Revenue"),
            "operating_expense_ratio_pct": _safe_ratio_pct(opex, revenue, "Operating expenses", "Revenue"),
            "current_ratio": _safe_multiple(current_assets, current_liabilities, "Current assets", "Current liabilities"),
            "quick_ratio": _safe_multiple(
                quick_assets,
                current_liabilities,
                "Quick assets (current assets - inventory)",
                "Current liabilities",
            ),
            "debt_to_equity": _safe_multiple(total_debt, total_equity, "Total debt", "Total equity"),
            "interest_coverage": _safe_multiple(ebit, interest_expense, "EBIT", "Interest expense"),
        },
        "disclosure": (
            "All KPIs and ratios are computed deterministically from supplied finite Decimal inputs. "
            "Missing or non-positive denominators return null rather than zero or inferred values."
        ),
    }
