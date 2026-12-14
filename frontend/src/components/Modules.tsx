/** All 9 customer-facing Phase 3E modules (strictly backend-authoritative, zero JS financial math). */

import { useState } from "react";
import { downloadTemplateBlob, uploadFinancialWorkbook } from "../lib/apiClient";
import { formatInrExact, formatPctExact, reconLabel } from "../lib/format";
import type {
  CfoIntelligence,
  FinancialUploadSummary,
  RouteId,
  SideIntelligence,
  WorkspaceAgentStatus,
  WorkspaceMember,
  WorkspaceRole,
} from "../types";
import { AgingBarChart, ConcentrationBarChart, LiquidityHorizonChart } from "./Charts";

function KpiCard({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "positive" | "warning" | "high" | "info";
}) {
  return (
    <div className={`kpi-card ${tone ? `kpi-card--${tone}` : ""}`}>
      <p className="kpi-label">{label}</p>
      <p className="kpi-value">{value}</p>
      {sub && <p className="kpi-sub">{sub}</p>}
    </div>
  );
}

export function ExecutiveDashboard({
  intel,
  onNavigate,
}: {
  intel: CfoIntelligence;
  onNavigate: (r: RouteId) => void;
}) {
  const lin = intel.lineage;
  const dq = intel.data_quality;
  const h7 = intel.cash_and_liquidity.horizons["7d"];
  const gapPositive = h7.indicative_funding_gap !== "0.00";

  return (
    <div>
      <div className="toolbar">
        <div>
          <h2 className="page-title">Executive Dashboard</h2>
          <p className="page-sub">
            {lin.company_name} &middot; Snapshot v{lin.upload_version} &middot; As of {lin.as_of_date}
          </p>
        </div>
        <div className="btn-row">
          <button type="button" className="btn btn--secondary" onClick={() => onNavigate("upload")}>
            Upload Snapshot
          </button>
          <button type="button" className="btn btn--primary" onClick={() => onNavigate("brief")}>
            Open Business Brief
          </button>
        </div>
      </div>

      {dq.is_historical_eval_override && (
        <div className="banner banner--info" role="status">
          Historical evaluation override active (selected {lin.evaluation_date}). Current staleness vs UTC{" "}
          {lin.utc_current_date}: {dq.current_staleness_days} day(s).
        </div>
      )}

      <div className="status-strip">
        <span className={`badge badge--${dq.ar_reconciliation_status === "reconciled" ? "low" : "medium"}`}>
          AR: {reconLabel(dq.ar_reconciliation_status)}
        </span>
        <span className={`badge badge--${dq.ap_reconciliation_status === "reconciled" ? "low" : "medium"}`}>
          AP: {reconLabel(dq.ap_reconciliation_status)}
        </span>
        <span className="badge badge--info">Current Staleness: {dq.current_staleness_days}d</span>
      </div>

      <div className="kpi-grid">
        <KpiCard label="Reported Cash & Bank" value={formatInrExact(intel.cash_and_liquidity.reported_cash_and_bank)} />
        <KpiCard
          label="Total Receivables"
          value={formatInrExact(intel.receivables.total_outstanding)}
          sub={`Overdue: ${formatInrExact(intel.receivables.confirmed_overdue.total)}`}
        />
        <KpiCard
          label="Total Payables"
          value={formatInrExact(intel.payables.total_outstanding)}
          sub={`Overdue: ${formatInrExact(intel.payables.confirmed_overdue.total)}`}
        />
        <KpiCard
          label="Net Trade Exposure"
          value={formatInrExact(intel.working_capital_exposure.net_trade_exposure)}
          sub="AR minus AP (not full working capital)"
        />
        <KpiCard
          label="7-Day Obligations"
          value={formatInrExact(h7.identified_obligations)}
          sub={`Coverage: ${formatPctExact(h7.cash_coverage_pct, "N/A")}`}
          tone={gapPositive ? "high" : "positive"}
        />
        <KpiCard
          label="Indicative 7d Funding Gap"
          value={formatInrExact(h7.indicative_funding_gap)}
          tone={gapPositive ? "high" : "positive"}
        />
        <KpiCard
          label="AR Due Date Unknown"
          value={formatInrExact(intel.receivables.due_date_unknown.total)}
          sub={`${intel.receivables.due_date_unknown.count} item(s) excluded from overdue`}
          tone={intel.receivables.due_date_unknown.count > 0 ? "warning" : undefined}
        />
        <KpiCard
          label="AP Due Date Unknown"
          value={formatInrExact(intel.payables.due_date_unknown.total)}
          sub={`${intel.payables.due_date_unknown.count} item(s) excluded from overdue`}
          tone={intel.payables.due_date_unknown.count > 0 ? "warning" : undefined}
        />
      </div>

      <div className="two-col">
        <div className="card">
          <h3 className="card-title">Top Financial Risks</h3>
          <ul className="item-list">
            {intel.risks.slice(0, 5).map((r) => (
              <li key={r.code}>
                <span className={`badge badge--${r.severity}`}>{r.severity.toUpperCase()}</span>{" "}
                <strong>{r.code}</strong>
                <p className="caption">{r.explanation}</p>
              </li>
            ))}
          </ul>
          <button type="button" className="btn-link" onClick={() => onNavigate("risks")}>
            View all risk indicators &rarr;
          </button>
        </div>

        <div className="card">
          <h3 className="card-title">Prioritized Management Actions</h3>
          <ul className="item-list">
            {intel.management_actions.map((a) => (
              <li key={a.code}>
                <span className={`badge badge--${a.priority}`}>{a.priority.toUpperCase()}</span>{" "}
                <strong>{a.code}</strong>
                <p className="caption">{a.action}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <p className="caption">{intel.accuracy_disclosure}</p>
    </div>
  );
}

export function UploadWizard({
  token,
  workspaceId,
  role,
  onUploaded,
  onOpenReport,
}: {
  token: string;
  workspaceId: string;
  role: WorkspaceRole;
  onUploaded: () => void;
  onOpenReport: (uploadId: string) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<{ status: number; summary: FinancialUploadSummary } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const canUpload = role === "owner" || role === "admin" || role === "analyst";

  async function handleDownloadTemplate() {
    setErr(null);
    try {
      const blob = await downloadTemplateBlob(token, workspaceId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "sanmitra_cfo_snapshot_template.xlsx";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to download template.");
    }
  }

  async function handleUpload() {
    if (!file) return;
    setErr(null);
    setResult(null);
    setUploading(true);
    try {
      const res = await uploadFinancialWorkbook(token, workspaceId, file);
      setResult(res);
      onUploaded();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div>
      <h2 className="page-title">Financial Upload Wizard</h2>
      <p className="page-sub">Submit a values-only INR .xlsx snapshot (max 5 MiB). Raw workbooks are not retained after validation.</p>

      <div className="two-col">
        <div className="card">
          <h3 className="card-title">Step 1: Prepare Workbook</h3>
          <ul className="brief-list">
            <li>Format: unencrypted <strong>.xlsx</strong> only (no macros, external links, or formulas)</li>
            <li>Sheets: <code>Summary</code>, <code>Receivables</code>, <code>Payables</code></li>
            <li>Currency: <strong>INR</strong> only; ordinary outstanding invoices and bills only</li>
            <li>Credit notes, advances, overpayments, and overdrafts are explicitly rejected in MVP</li>
            <li>Blank due dates are classified as <strong>Due Date Unknown</strong> (not overdue)</li>
          </ul>
          <button type="button" className="btn btn--secondary" onClick={handleDownloadTemplate}>
            Download Values-Only Template (.xlsx)
          </button>
        </div>

        <div className="card">
          <h3 className="card-title">Step 2: Upload &amp; Validate</h3>
          {!canUpload ? (
            <div className="banner banner--info">
              Your role ({role}) is read-only. Ask an owner, admin, or analyst to upload financial snapshots.
            </div>
          ) : (
            <>
              <label className="field-label" htmlFor="xlsx-input">
                Select .xlsx file (max 5 MiB)
              </label>
              <input
                id="xlsx-input"
                type="file"
                accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <div className="btn-row" style={{ marginTop: 14 }}>
                <button
                  type="button"
                  className="btn btn--primary"
                  disabled={!file || uploading}
                  onClick={handleUpload}
                >
                  {uploading ? "Uploading & Validating\u2026" : "Upload & Validate Workbook"}
                </button>
              </div>
              {uploading && (
                <p className="caption" role="status" aria-live="polite">
                  Upload in progress (indeterminate). Do not close this tab.
                </p>
              )}
            </>
          )}
          {err && <div className="banner banner--high" role="alert">{err}</div>}
        </div>
      </div>

      {result && (
        <div className="card" style={{ marginTop: 16 }}>
          <h3 className="card-title">
            Validation Result:{" "}
            <span className={`badge badge--${result.summary.status === "accepted" ? "low" : "high"}`}>
              {result.summary.status.toUpperCase()}
            </span>
            {result.summary.is_duplicate && <span className="badge badge--info" style={{ marginLeft: 8 }}>Duplicate Retry (HTTP {result.status})</span>}
          </h3>
          <p className="card-sub">
            Version v{result.summary.version_number} &middot; AR: {reconLabel(result.summary.ar_reconciliation_status)} &middot; AP:{" "}
            {reconLabel(result.summary.ap_reconciliation_status)} &middot; Report eligible: {result.summary.report_eligible ? "Yes" : "No"}
          </p>
          {result.summary.issues.length > 0 && (
            <div className="table-wrap">
              <table className="fin-table">
                <thead>
                  <tr>
                    <th>Severity</th>
                    <th>Code</th>
                    <th>Sheet / Row</th>
                    <th>Message</th>
                  </tr>
                </thead>
                <tbody>
                  {result.summary.issues.map((i, idx) => (
                    <tr key={`${i.code}-${idx}`}>
                      <td><span className={`badge badge--${i.severity === "error" ? "high" : "medium"}`}>{i.severity}</span></td>
                      <td className="mono-small">{i.code}</td>
                      <td>{[i.source_sheet, i.source_row].filter(Boolean).join(" : ") || "\u2014"}</td>
                      <td>{i.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {result.summary.status === "accepted" && result.summary.report_eligible && (
            <button
              type="button"
              className="btn btn--primary"
              style={{ marginTop: 12 }}
              onClick={() => onOpenReport(result.summary.upload_id)}
            >
              Open CFO Intelligence for v{result.summary.version_number}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export function SnapshotHistory({
  uploads,
  activeUploadId,
  onSelect,
}: {
  uploads: FinancialUploadSummary[];
  activeUploadId: string | null;
  onSelect: (uploadId: string) => void;
}) {
  return (
    <div>
      <h2 className="page-title">Snapshot History</h2>
      <p className="page-sub">Explicitly choose one accepted, report-eligible upload. Snapshots are never silently combined.</p>
      <div className="card">
        {uploads.length === 0 ? (
          <p className="empty-inline">No uploads found in this workspace yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="fin-table">
              <thead>
                <tr>
                  <th>Version</th>
                  <th>Company</th>
                  <th>As Of Date</th>
                  <th>Status</th>
                  <th>AR / AP Recon</th>
                  <th>Eligible</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {uploads.map((u) => (
                  <tr key={u.upload_id} className={u.upload_id === activeUploadId ? "row-active" : undefined}>
                    <td>v{u.version_number}</td>
                    <td>{u.company_name ?? u.sanitized_filename}</td>
                    <td>{u.as_of_date ?? "\u2014"}</td>
                    <td>
                      <span className={`badge badge--${u.status === "accepted" ? "low" : "high"}`}>
                        {u.status}
                      </span>
                    </td>
                    <td>{reconLabel(u.ar_reconciliation_status)} / {reconLabel(u.ap_reconciliation_status)}</td>
                    <td>{u.report_eligible ? "Yes" : "No"}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn--secondary btn--sm"
                        disabled={!u.report_eligible || u.status !== "accepted"}
                        onClick={() => onSelect(u.upload_id)}
                      >
                        {u.upload_id === activeUploadId ? "Selected" : "Open"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function SideIntelligenceView({
  side,
  heading,
  entityLabel,
}: {
  side: SideIntelligence;
  heading: string;
  entityLabel: string;
}) {
  return (
    <div>
      <h2 className="page-title">{heading}</h2>
      <p className="page-sub">Authoritative classification, confirmed aging, and {entityLabel.toLowerCase()} concentration</p>
      <div className="kpi-grid">
        <KpiCard label="Total Outstanding" value={formatInrExact(side.total_outstanding)} sub={`${side.item_count} item(s)`} />
        <KpiCard
          label="Confirmed Overdue"
          value={formatInrExact(side.confirmed_overdue.total)}
          sub={`${side.confirmed_overdue.count} item(s) \u00b7 ${formatPctExact(side.confirmed_overdue.share_pct)}`}
          tone={side.confirmed_overdue.count > 0 ? "high" : "positive"}
        />
        <KpiCard label="Due Today" value={formatInrExact(side.due_today.total)} sub={`${side.due_today.count} item(s)`} />
        <KpiCard label="Not Yet Due" value={formatInrExact(side.not_yet_due.total)} sub={`${side.not_yet_due.count} item(s)`} />
        <KpiCard
          label="Due Date Unknown"
          value={formatInrExact(side.due_date_unknown.total)}
          sub={`${side.due_date_unknown.count} item(s) \u00b7 Excluded from overdue`}
          tone={side.due_date_unknown.count > 0 ? "warning" : undefined}
        />
      </div>

      <div className="two-col">
        <AgingBarChart side={side} title={`${heading} Aging`} />
        <ConcentrationBarChart side={side} title={`${entityLabel} Concentration`} />
      </div>

      {side.top_overdue.length > 0 && (
        <div className="card" style={{ marginTop: 16 }}>
          <h3 className="card-title">Top Confirmed Overdue Items</h3>
          <div className="table-wrap">
            <table className="fin-table">
              <thead>
                <tr>
                  <th>Party</th>
                  <th>Bill No</th>
                  <th>Due Date</th>
                  <th className="num">Days Overdue</th>
                  <th className="num">Amount (INR)</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {side.top_overdue.map((it) => (
                  <tr key={`${it.source_sheet}-${it.source_row}`}>
                    <td>{it.party}</td>
                    <td>{it.bill_no}</td>
                    <td>{it.due_date ?? "\u2014"}</td>
                    <td className="num">{it.days_overdue}</td>
                    <td className="num">{formatInrExact(it.amount)}</td>
                    <td className="mono-small">{it.source_sheet} r{it.source_row}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function LiquidityView({ intel }: { intel: CfoIntelligence }) {
  const liq = intel.cash_and_liquidity;
  return (
    <div>
      <h2 className="page-title">Cash &amp; Liquidity</h2>
      <p className="page-sub">Identified payment obligations and indicative funding gaps (not a comprehensive cash flow forecast)</p>
      <div className="kpi-grid">
        <KpiCard label="Reported Cash & Bank" value={formatInrExact(liq.reported_cash_and_bank)} />
        {(["7d", "14d", "30d"] as const).map((k) => {
          const h = liq.horizons[k];
          return (
            <KpiCard
              key={k}
              label={`${h.horizon_days}-Day Obligations`}
              value={formatInrExact(h.identified_obligations)}
              sub={`Gap: ${formatInrExact(h.indicative_funding_gap)} \u00b7 Cov: ${formatPctExact(h.cash_coverage_pct)}`}
              tone={h.indicative_funding_gap !== "0.00" ? "high" : "positive"}
            />
          );
        })}
      </div>
      <LiquidityHorizonChart cashStr={liq.reported_cash_and_bank} horizons={liq.horizons} />
      <p className="caption" style={{ marginTop: 12 }}>{liq.disclaimer}</p>
    </div>
  );
}

export function RisksView({ intel }: { intel: CfoIntelligence }) {
  return (
    <div>
      <h2 className="page-title">Financial Risk Indicators</h2>
      <p className="page-sub">Transparent rule-based SME heuristics (evaluated on unrounded ratios; no composite risk score)</p>
      <div className="card">
        <div className="table-wrap">
          <table className="fin-table">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Code</th>
                <th>Observed</th>
                <th>Threshold</th>
                <th>Explanation</th>
              </tr>
            </thead>
            <tbody>
              {intel.risks.map((r) => (
                <tr key={r.code}>
                  <td><span className={`badge badge--${r.severity}`}>{r.severity.toUpperCase()}</span></td>
                  <td className="mono-small">{r.code}</td>
                  <td>{r.observed_value}</td>
                  <td>{r.threshold}</td>
                  <td>{r.explanation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function SettingsView({
  email,
  role,
  workspaceName,
  members,
  agents,
  onLogout,
}: {
  email: string;
  role: WorkspaceRole;
  workspaceName: string;
  members: WorkspaceMember[];
  agents: WorkspaceAgentStatus[];
  onLogout: () => void;
}) {
  return (
    <div>
      <div className="toolbar">
        <div>
          <h2 className="page-title">Workspace &amp; Account Settings</h2>
          <p className="page-sub">{workspaceName} &middot; Signed in as {email} ({role})</p>
        </div>
        <button type="button" className="btn btn--secondary" onClick={onLogout}>
          Sign Out
        </button>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <h3 className="card-title">Platform Availability</h3>
        <ul className="brief-list">
          <li>Financial Workbook Ingestion: <span className="badge badge--low">Available</span></li>
          <li>Deterministic CFO Reporting &amp; Business Brief: <span className="badge badge--low">Available</span></li>
          <li>Autonomous CFO Agent Execution: <span className="badge badge--info">Not yet available</span></li>
        </ul>
      </div>

      <div className="two-col">
        <div className="card">
          <h3 className="card-title">Agent Entitlements</h3>
          {agents.length === 0 ? (
            <p className="empty-inline">No agent entitlements returned.</p>
          ) : (
            <ul className="item-list">
              {agents.map((a) => (
                <li key={a.agent_key}>
                  <strong>{a.display_name}</strong>{" "}
                  <span className={`badge badge--${a.entitled ? "low" : "medium"}`}>
                    {a.entitled ? `Entitled (${a.entitlement_status ?? "active"})` : "Not entitled"}
                  </span>
                  <p className="caption">Read reports: {a.can_view_reports ? "Yes" : "No"} &middot; Autonomous execution: {a.execution_engine_available ? "Yes" : "Not yet available"}</p>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="card">
          <h3 className="card-title">Workspace Members</h3>
          <div className="table-wrap">
            <table className="fin-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Role</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {members.map((m) => (
                  <tr key={m.id}>
                    <td>{m.display_name ?? m.email ?? "Member"}</td>
                    <td>{m.role}</td>
                    <td>{m.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
