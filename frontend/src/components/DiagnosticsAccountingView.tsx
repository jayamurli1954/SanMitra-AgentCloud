/**
 * CFO-01 (Diagnostic Readiness) & CFO-02 (Trial Balance & Bank-to-Book Reconciliation) view.
 * Read-only accounting oversight; zero client-side financial arithmetic.
 */

import { useState } from "react";
import { checkTrialBalance, evaluateDiagnosticReadiness, runBankReconciliation } from "../lib/apiClient";
import { formatInrExact } from "../lib/format";
import type { BankReconResponse, DiagnosticReadinessResponse, TrialBalanceCheckResponse } from "../types";

export function DiagnosticsAccountingView({
  token,
  workspaceId,
  workspaceName,
}: {
  token: string;
  workspaceId: string;
  workspaceName: string;
}) {
  const [depth, setDepth] = useState<"essential" | "comprehensive" | "strategic">("essential");
  const [hasBank, setHasBank] = useState(true);
  const [bankRec, setBankRec] = useState(true);
  const [bankFresh, setBankFresh] = useState(true);
  const [readiness, setReadiness] = useState<DiagnosticReadinessResponse | null>(null);

  const [tbCsv, setTbCsv] = useState("1001, Cash & Bank, 500000, 0, asset\n2001, Share Capital, 0, 500000, equity");
  const [tbRes, setTbRes] = useState<TrialBalanceCheckResponse | null>(null);

  const [bookBal, setBookBal] = useState("");
  const [bankBal, setBankBal] = useState("");
  const [deposits, setDeposits] = useState("");
  const [cheques, setCheques] = useState("");
  const [reconRes, setReconRes] = useState<BankReconResponse | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onCheckReadiness() {
    setBusy(true);
    setError(null);
    try {
      const res = await evaluateDiagnosticReadiness(token, workspaceId, {
        company_name: workspaceName,
        diagnostic_depth: depth,
        datasets: [
          {
            dataset_name: "Bank & Cash Statements",
            has_source_evidence: hasBank,
            reconciled: bankRec,
            is_fresh: bankFresh,
          },
        ],
      });
      setReadiness(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Readiness check failed.");
    } finally {
      setBusy(false);
    }
  }

  async function onCheckTb() {
    setBusy(true);
    setError(null);
    try {
      const lines = tbCsv
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean)
        .map((l) => {
          const [account_code, account_name, debit, credit, account_type] = l.split(",").map((s) => s.trim());
          return {
            account_code: account_code ?? "",
            account_name: account_name ?? "",
            debit: debit ?? "0",
            credit: credit ?? "0",
            account_type: account_type || undefined,
          };
        });
      const res = await checkTrialBalance(token, workspaceId, lines);
      setTbRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Trial balance check failed.");
    } finally {
      setBusy(false);
    }
  }

  async function onRunBankRecon() {
    setBusy(true);
    setError(null);
    try {
      const res = await runBankReconciliation(token, workspaceId, {
        book_balance: bookBal,
        bank_statement_balance: bankBal,
        deposits_in_transit: deposits.trim() || undefined,
        unpresented_cheques: cheques.trim() || undefined,
      });
      setReconRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bank reconciliation failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <div>
        <h2 className="page-title">Diagnostics &amp; Accounting</h2>
        <p className="page-sub">
          CFO-01 engagement readiness &amp; CFO-02 trial balance / bank-to-book reconciliation (read-only)
        </p>
      </div>

      {error && (
        <div className="banner banner--error" role="alert">
          {error}
        </div>
      )}

      <section className="card">
        <div className="toolbar">
          <h3>Engagement Readiness Scorecard (CFO-01)</h3>
          <button type="button" className="btn btn--primary" disabled={busy} onClick={() => void onCheckReadiness()}>
            Evaluate Readiness
          </button>
        </div>
        <div className="kpi-grid">
          <label className="field">
            <span>Diagnostic Depth</span>
            <select value={depth} onChange={(e) => setDepth(e.target.value as typeof depth)}>
              <option value="essential">Essential</option>
              <option value="comprehensive">Comprehensive</option>
              <option value="strategic">Strategic</option>
            </select>
          </label>
          <label className="field">
            <span>Source Evidence Available</span>
            <input type="checkbox" checked={hasBank} onChange={(e) => setHasBank(e.target.checked)} />
          </label>
          <label className="field">
            <span>Reconciled</span>
            <input type="checkbox" checked={bankRec} onChange={(e) => setBankRec(e.target.checked)} />
          </label>
          <label className="field">
            <span>Fresh / Current</span>
            <input type="checkbox" checked={bankFresh} onChange={(e) => setBankFresh(e.target.checked)} />
          </label>
        </div>
        {readiness && (
          <div className="stack">
            <div className="kpi-grid">
              <div className="kpi-card">
                <span className="kpi-label">Overall Readiness</span>
                <span className="kpi-value">{readiness.overall_readiness.toUpperCase()}</span>
                <span className="caption">Depth: {readiness.diagnostic_depth}</span>
              </div>
            </div>
            <p className="caption">{readiness.disclosure}</p>
          </div>
        )}
      </section>

      <section className="card">
        <div className="toolbar">
          <h3>Trial Balance Integrity Check (CFO-02.03)</h3>
          <button type="button" className="btn btn--primary" disabled={busy} onClick={() => void onCheckTb()}>
            Verify Balance
          </button>
        </div>
        <label className="field">
          <span>One per line: Code, Name, Debit, Credit, Type (opt.)</span>
          <textarea rows={4} value={tbCsv} onChange={(e) => setTbCsv(e.target.value)} />
        </label>
        {tbRes && (
          <div className="stack">
            <div className="kpi-grid">
              <div className="kpi-card">
                <span className="kpi-label">Status</span>
                <span className="kpi-value">{tbRes.status.toUpperCase()}</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Total Debits / Credits</span>
                <span className="kpi-value">
                  {formatInrExact(tbRes.total_debits)} / {formatInrExact(tbRes.total_credits)}
                </span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Imbalance</span>
                <span className="kpi-value">{formatInrExact(tbRes.imbalance)}</span>
              </div>
            </div>
            <p className="caption">{tbRes.disclosure}</p>
          </div>
        )}
      </section>

      <section className="card">
        <div className="toolbar">
          <h3>Bank-to-Book Reconciliation Bridge (CFO-02.07)</h3>
          <button type="button" className="btn btn--primary" disabled={busy} onClick={() => void onRunBankRecon()}>
            Reconcile
          </button>
        </div>
        <div className="kpi-grid">
          <label className="field">
            <span>Book Balance (INR)</span>
            <input type="text" value={bookBal} onChange={(e) => setBookBal(e.target.value)} placeholder="500000.00" />
          </label>
          <label className="field">
            <span>Bank Statement Balance (INR)</span>
            <input type="text" value={bankBal} onChange={(e) => setBankBal(e.target.value)} placeholder="500000.00" />
          </label>
          <label className="field">
            <span>Deposits in Transit</span>
            <input type="text" value={deposits} onChange={(e) => setDeposits(e.target.value)} placeholder="0.00" />
          </label>
          <label className="field">
            <span>Unpresented Cheques</span>
            <input type="text" value={cheques} onChange={(e) => setCheques(e.target.value)} placeholder="0.00" />
          </label>
        </div>
        {reconRes && (
          <div className="stack">
            <div className="kpi-grid">
              <div className="kpi-card">
                <span className="kpi-label">Status</span>
                <span className="kpi-value">{reconRes.status.toUpperCase()}</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Adjusted Bank / Book</span>
                <span className="kpi-value">
                  {formatInrExact(reconRes.adjusted_bank_balance)} / {formatInrExact(reconRes.adjusted_book_balance)}
                </span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Unexplained Difference</span>
                <span className="kpi-value">{formatInrExact(reconRes.unexplained_difference)}</span>
              </div>
            </div>
            <p className="caption">{reconRes.disclosure}</p>
          </div>
        )}
      </section>
    </div>
  );
}
