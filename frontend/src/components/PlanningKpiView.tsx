/**
 * CFO-03 (Budget vs Actual & Rolling Forecast) & CFO-06 (Performance KPIs) view.
 * Zero client-side financial arithmetic — all calculations run on the deterministic backend engine.
 */

import { useState } from "react";
import { calculateBudgetVariance, calculatePerformanceKpis } from "../lib/apiClient";
import { formatInrExact } from "../lib/format";
import type { BudgetVarianceResponse, PerformanceKpiResponse } from "../types";

interface EditableLine {
  category: string;
  direction: "higher_is_better" | "lower_is_better";
  budget_amount: string;
  actual_amount: string;
  remaining_forecast_amount: string;
}

export function PlanningKpiView({
  token,
  workspaceId,
}: {
  token: string;
  workspaceId: string;
}) {
  const [lines, setLines] = useState<EditableLine[]>([
    { category: "Operating Revenue", direction: "higher_is_better", budget_amount: "", actual_amount: "", remaining_forecast_amount: "" },
    { category: "Operating Expenses", direction: "lower_is_better", budget_amount: "", actual_amount: "", remaining_forecast_amount: "" },
  ]);
  const [variance, setVariance] = useState<BudgetVarianceResponse | null>(null);
  const [kpiInputs, setKpiInputs] = useState<Record<string, string>>({
    revenue: "",
    cogs: "",
    opex: "",
    ebitda: "",
    ebit: "",
    interest_expense: "",
    net_profit: "",
    current_assets: "",
    inventory: "",
    current_liabilities: "",
    total_debt: "",
    total_equity: "",
  });
  const [kpis, setKpis] = useState<PerformanceKpiResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function updateLine(idx: number, patch: Partial<EditableLine>) {
    setLines((prev) => prev.map((row, i) => (i === idx ? { ...row, ...patch } : row)));
  }

  async function runVariance() {
    setBusy(true);
    setError(null);
    try {
      const payload = lines.map((l) => ({
        category: l.category,
        direction: l.direction,
        budget_amount: l.budget_amount,
        actual_amount: l.actual_amount,
        remaining_forecast_amount: l.remaining_forecast_amount.trim() || undefined,
      }));
      const res = await calculateBudgetVariance(token, workspaceId, payload);
      setVariance(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Variance calculation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function runKpis() {
    setBusy(true);
    setError(null);
    try {
      const clean: Record<string, string | undefined> = {};
      for (const [k, v] of Object.entries(kpiInputs)) {
        if (v.trim()) clean[k] = v.trim();
      }
      const res = await calculatePerformanceKpis(token, workspaceId, clean);
      setKpis(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "KPI calculation failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <div className="toolbar">
        <div>
          <h2 className="page-title">Planning &amp; KPIs</h2>
          <p className="page-sub">
            CFO-03 budget-vs-actual variance &amp; rolling forecast &middot; CFO-06 financial ratio library
          </p>
        </div>
      </div>

      {error && (
        <div className="banner banner--error" role="alert">
          {error}
        </div>
      )}

      <section className="card">
        <div className="toolbar">
          <h3>Budget vs. Actual &amp; Rolling Forecast (CFO-03)</h3>
          <div className="btn-row">
            <button
              type="button"
              className="btn btn--secondary"
              disabled={busy}
              onClick={() =>
                setLines([
                  { category: "Operating Revenue", direction: "higher_is_better", budget_amount: "1200000", actual_amount: "1285000", remaining_forecast_amount: "450000" },
                  { category: "Operating Expenses", direction: "lower_is_better", budget_amount: "850000", actual_amount: "810000", remaining_forecast_amount: "290000" },
                ])
              }
            >
              Load Sample
            </button>
            <button type="button" className="btn btn--primary" disabled={busy} onClick={() => void runVariance()}>
              Calculate Variance
            </button>
          </div>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Category</th>
                <th>Direction</th>
                <th>Budget (INR)</th>
                <th>Actual (INR)</th>
                <th>Remaining Forecast</th>
              </tr>
            </thead>
            <tbody>
              {lines.map((line, idx) => (
                <tr key={idx}>
                  <td>
                    <input
                      type="text"
                      value={line.category}
                      onChange={(e) => updateLine(idx, { category: e.target.value })}
                    />
                  </td>
                  <td>
                    <select
                      value={line.direction}
                      onChange={(e) =>
                        updateLine(idx, {
                          direction: e.target.value as EditableLine["direction"],
                        })
                      }
                    >
                      <option value="higher_is_better">Higher is better</option>
                      <option value="lower_is_better">Lower is better</option>
                    </select>
                  </td>
                  <td>
                    <input
                      type="text"
                      value={line.budget_amount}
                      onChange={(e) => updateLine(idx, { budget_amount: e.target.value })}
                      placeholder="0.00"
                    />
                  </td>
                  <td>
                    <input
                      type="text"
                      value={line.actual_amount}
                      onChange={(e) => updateLine(idx, { actual_amount: e.target.value })}
                      placeholder="0.00"
                    />
                  </td>
                  <td>
                    <input
                      type="text"
                      value={line.remaining_forecast_amount}
                      onChange={(e) => updateLine(idx, { remaining_forecast_amount: e.target.value })}
                      placeholder="Optional"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {variance && (
          <div className="stack">
            <div className="kpi-grid">
              <div className="kpi-card">
                <span className="kpi-label">Net Surplus (Budget)</span>
                <span className="kpi-value">{formatInrExact(variance.summary.net_surplus_budget)}</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Net Surplus (Actual)</span>
                <span className="kpi-value">{formatInrExact(variance.summary.net_surplus_actual)}</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Net Variance</span>
                <span className="kpi-value">{formatInrExact(variance.summary.net_variance_vs_budget.favourable_variance)}</span>
                <span className="caption">
                  {variance.summary.net_variance_vs_budget.status} (
                  {variance.summary.net_variance_vs_budget.variance_pct ?? "N/A"}%)
                </span>
              </div>
            </div>
            <p className="caption">{variance.disclosure}</p>
          </div>
        )}
      </section>

      <section className="card">
        <div className="toolbar">
          <h3>Performance KPIs &amp; Ratios (CFO-06)</h3>
          <button type="button" className="btn btn--primary" disabled={busy} onClick={() => void runKpis()}>
            Compute KPIs
          </button>
        </div>
        <div className="kpi-grid">
          {Object.entries(kpiInputs).map(([key, val]) => (
            <label key={key} className="field">
              <span>{key.replace(/_/g, " ")}</span>
              <input
                type="text"
                value={val}
                onChange={(e) => setKpiInputs((prev) => ({ ...prev, [key]: e.target.value }))}
                placeholder="Optional"
              />
            </label>
          ))}
        </div>
        {kpis && (
          <div className="kpi-grid">
            <div className="kpi-card">
              <span className="kpi-label">Gross Margin</span>
              <span className="kpi-value">{kpis.kpis.gross_margin_pct.value ?? "N/A"}%</span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">EBITDA Margin</span>
              <span className="kpi-value">{kpis.kpis.ebitda_margin_pct.value ?? "N/A"}%</span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Net Margin</span>
              <span className="kpi-value">{kpis.kpis.net_margin_pct.value ?? "N/A"}%</span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Current / Quick Ratio</span>
              <span className="kpi-value">
                {kpis.kpis.current_ratio.value ?? "N/A"}x / {kpis.kpis.quick_ratio.value ?? "N/A"}x
              </span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Debt / Equity</span>
              <span className="kpi-value">{kpis.kpis.debt_to_equity.value ?? "N/A"}x</span>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Interest Coverage</span>
              <span className="kpi-value">{kpis.kpis.interest_coverage.value ?? "N/A"}x</span>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
