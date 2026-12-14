/**
 * SanMitra AgentCloud — Phase 3E CFO Platform Shell.
 * Memory-only auth & financial state, AbortController + generation guards, WCAG AA design tokens.
 */

import { useEffect, useReducer, useRef, useState } from "react";
import { BriefView } from "./components/BriefView";
import {
  ExecutiveDashboard,
  LiquidityView,
  RisksView,
  SettingsView,
  SideIntelligenceView,
  SnapshotHistory,
  UploadWizard,
} from "./components/Modules";
import {
  ApiError,
  createOnboardingWorkspace,
  createOrVerifySession,
  fetchBusinessBrief,
  fetchCfoIntelligence,
  fetchOnboardingStatus,
  fetchUploads,
  fetchWorkspaceAgents,
  fetchWorkspaceMembers,
  logoutSession,
} from "./lib/apiClient";
import { buildHashRoute, parseHashRoute } from "./lib/router";
import { INITIAL_STATE, appReducer } from "./lib/state";
import type { RouteId } from "./types";

const NAV_ITEMS: ReadonlyArray<{ id: RouteId; label: string }> = [
  { id: "dashboard", label: "Executive Dashboard" },
  { id: "upload", label: "Upload Workbook" },
  { id: "history", label: "Snapshot History" },
  { id: "receivables", label: "Receivables" },
  { id: "payables", label: "Payables" },
  { id: "liquidity", label: "Cash & Liquidity" },
  { id: "risks", label: "Risk Indicators" },
  { id: "brief", label: "Business Brief" },
  { id: "settings", label: "Workspace & Settings" },
];

export default function App() {
  const [state, dispatch] = useReducer(appReducer, INITIAL_STATE);
  const [route, setRoute] = useState<RouteId>(() => parseHashRoute(window.location.hash).route);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [tokenInput, setTokenInput] = useState("");
  const [authBusy, setAuthBusy] = useState(false);
  const [wsName, setWsName] = useState("");
  const [wsSlug, setWsSlug] = useState("");
  const [wsBusy, setWsBusy] = useState(false);
  const wsAbortRef = useRef<AbortController | null>(null);
  const reportAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const onHash = () => setRoute(parseHashRoute(window.location.hash).route);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  function navigate(next: RouteId) {
    setMobileMenuOpen(false);
    setRoute(next);
    window.location.hash = buildHashRoute(next);
  }

  async function handleSignIn(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = tokenInput.trim();
    if (!trimmed) return;
    setAuthBusy(true);
    dispatch({ type: "SET_ERROR", error: null });
    try {
      const session = await createOrVerifySession(trimmed);
      const onboarding = await fetchOnboardingStatus(trimmed);
      dispatch({ type: "SET_AUTH", token: trimmed, session, onboarding });
      setTokenInput("");
    } catch (err) {
      dispatch({
        type: "CLEAR_ALL",
        error: err instanceof Error ? err.message : "Authentication failed.",
      });
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleLogout() {
    wsAbortRef.current?.abort();
    reportAbortRef.current?.abort();
    const tok = state.token;
    dispatch({ type: "CLEAR_ALL" });
    setTokenInput("");
    if (tok) await logoutSession(tok);
  }

  async function handleCreateWorkspace(e: React.FormEvent) {
    e.preventDefault();
    if (!state.token || !wsName.trim() || !wsSlug.trim()) return;
    setWsBusy(true);
    try {
      await createOnboardingWorkspace(state.token, wsName.trim(), wsSlug.trim());
      const onboarding = await fetchOnboardingStatus(state.token);
      dispatch({ type: "SET_AUTH", token: state.token, session: state.session!, onboarding });
    } catch (err) {
      dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Workspace creation failed." });
    } finally {
      setWsBusy(false);
    }
  }

  function refreshWorkspaceData() {
    if (!state.token || !state.activeWorkspaceId) return;
    wsAbortRef.current?.abort();
    const ctrl = new AbortController();
    wsAbortRef.current = ctrl;
    const gen = state.generation;
    const wsId = state.activeWorkspaceId;
    const tok = state.token;
    dispatch({ type: "SET_LOADING", loading: true });

    Promise.all([
      fetchUploads(tok, wsId, ctrl.signal),
      fetchWorkspaceMembers(tok, wsId, ctrl.signal),
      fetchWorkspaceAgents(tok, wsId, ctrl.signal),
    ])
      .then(([upRes, members, agents]) => {
        dispatch({
          type: "APPLY_WORKSPACE_DATA",
          generation: gen,
          workspaceId: wsId,
          uploads: upRes.uploads,
          members,
          agents,
        });
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (err instanceof ApiError && err.status === 401) {
          dispatch({ type: "CLEAR_ALL", error: "Your session has expired. Please sign in again." });
          return;
        }
        dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to load workspace data." });
      });
  }

  useEffect(() => {
    if (!state.token || !state.activeWorkspaceId) return;
    refreshWorkspaceData();
    return () => wsAbortRef.current?.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.token, state.activeWorkspaceId]);

  useEffect(() => {
    if (!state.token || !state.activeWorkspaceId || !state.activeUploadId) return;
    reportAbortRef.current?.abort();
    const ctrl = new AbortController();
    reportAbortRef.current = ctrl;
    const gen = state.generation;
    const wsId = state.activeWorkspaceId;
    const upId = state.activeUploadId;
    const tok = state.token;
    dispatch({ type: "SET_LOADING", loading: true });

    Promise.all([
      fetchCfoIntelligence(tok, wsId, upId, ctrl.signal),
      fetchBusinessBrief(tok, wsId, upId, ctrl.signal),
    ])
      .then(([intelligence, brief]) => {
        dispatch({
          type: "APPLY_REPORT_DATA",
          generation: gen,
          workspaceId: wsId,
          uploadId: upId,
          intelligence,
          brief,
        });
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (err instanceof ApiError && err.status === 401) {
          dispatch({ type: "CLEAR_ALL", error: "Your session has expired. Please sign in again." });
          return;
        }
        if (err instanceof ApiError && (err.status === 403 || err.status === 404)) {
          dispatch({ type: "SELECT_UPLOAD", uploadId: null });
          dispatch({ type: "SET_ERROR", error: err.detail });
          return;
        }
        dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to load CFO report." });
      });
    return () => reportAbortRef.current?.abort();
  }, [state.token, state.activeWorkspaceId, state.activeUploadId, state.generation]);

  // 1. Unauthenticated Sign-In View (memory-only Bearer token — FE-R01)
  if (!state.token || !state.session || !state.onboarding) {
    return (
      <main className="auth-shell">
        <div className="auth-card">
          <img className="auth-logo" src="/sanmitra-logo.png" alt="SanMitra Tech Solutions" />
          <p className="eyebrow">SANMITRA AGENTCLOUD &middot; CFO AGENT</p>
          <h1>Financial intelligence built for clarity.</h1>
          <p className="card-sub">
            Sign in with your verified workspace session token. Tokens and financial payloads remain strictly in memory and are cleared on sign-out or reload.
          </p>
          {state.error && <div className="banner banner--high" role="alert">{state.error}</div>}
          <form onSubmit={handleSignIn} className="auth-form">
            <label className="field-label" htmlFor="jwt-input">Bearer Session Token (Dev / Pilot Auth)</label>
            <input
              id="jwt-input"
              type="password"
              autoComplete="off"
              placeholder="Paste verified JWT session token"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
            />
            <button type="submit" className="btn btn--primary" disabled={authBusy || !tokenInput.trim()}>
              {authBusy ? "Verifying Session\u2026" : "Sign In to CFO Workspace"}
            </button>
          </form>
        </div>
      </main>
    );
  }

  // 2. Onboarding: No workspace yet
  if (state.onboarding.workspaces.length === 0) {
    return (
      <main className="auth-shell">
        <div className="auth-card">
          <p className="eyebrow">ONBOARDING</p>
          <h1>Create your business workspace</h1>
          <p className="card-sub">Signed in as {state.session.user.email}</p>
          {state.error && <div className="banner banner--high" role="alert">{state.error}</div>}
          <form onSubmit={handleCreateWorkspace} className="auth-form">
            <label className="field-label" htmlFor="ws-name">Workspace Name</label>
            <input id="ws-name" value={wsName} onChange={(e) => setWsName(e.target.value)} placeholder="Acme Trading Pvt. Ltd." />
            <label className="field-label" htmlFor="ws-slug">Workspace Slug</label>
            <input id="ws-slug" value={wsSlug} onChange={(e) => setWsSlug(e.target.value)} placeholder="acme-trading" />
            <button type="submit" className="btn btn--primary" disabled={wsBusy}>
              {wsBusy ? "Creating\u2026" : "Create Workspace"}
            </button>
            <button type="button" className="btn btn--secondary" onClick={handleLogout}>Sign Out</button>
          </form>
        </div>
      </main>
    );
  }

  const activeWs =
    state.onboarding.workspaces.find((w) => w.workspace_id === state.activeWorkspaceId) ??
    state.onboarding.workspaces[0];

  const needsReport = ["dashboard", "receivables", "payables", "liquidity", "risks", "brief"].includes(route);

  return (
    <div className="app-layout">
      <aside className={`sidebar no-print ${mobileMenuOpen ? "sidebar--open" : ""}`} aria-label="Primary navigation">
        <div className="sidebar-brand">
          <img src="/sanmitra-logo.png" alt="SanMitra" className="sidebar-logo" />
          <div>
            <p className="eyebrow">AGENTCLOUD</p>
            <strong>CFO Agent</strong>
          </div>
        </div>
        <nav className="sidebar-nav">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${route === item.id ? "nav-item--active" : ""}`}
              onClick={() => navigate(item.id)}
              aria-current={route === item.id ? "page" : undefined}
            >
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          <p className="caption">Autonomous execution: Not yet available</p>
          <button type="button" className="btn btn--secondary btn--sm" onClick={handleLogout}>
            Sign Out
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar no-print">
          <button
            type="button"
            className="btn btn--secondary btn--sm mobile-menu-btn"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label="Toggle navigation menu"
          >
            Menu
          </button>
          <div className="topbar-context">
            <label htmlFor="ws-select" className="sr-only">Active Workspace</label>
            <select
              id="ws-select"
              value={activeWs.workspace_id}
              onChange={(e) => dispatch({ type: "SELECT_WORKSPACE", workspaceId: e.target.value })}
            >
              {state.onboarding.workspaces.map((w) => (
                <option key={w.workspace_id} value={w.workspace_id}>
                  {w.name} ({w.role})
                </option>
              ))}
            </select>
            {state.intelligence && (
              <span className="context-pill">
                v{state.intelligence.lineage.upload_version} &middot; {state.intelligence.lineage.as_of_date}
              </span>
            )}
          </div>
          <span className="caption">{state.session.user.email}</span>
        </header>

        <main className="content">
          {!activeWs.cfo_agent_entitled && (
            <div className="banner banner--warning" role="status">
              This workspace does not currently have an active CFO Agent entitlement. Contact SanMitra support to activate pilot access.
            </div>
          )}
          {state.error && <div className="banner banner--high" role="alert">{state.error}</div>}
          {state.loading && <p className="caption" role="status">Loading authoritative financial data&hellip;</p>}

          {route === "upload" && (
            <UploadWizard
              token={state.token}
              workspaceId={activeWs.workspace_id}
              role={activeWs.role}
              onUploaded={refreshWorkspaceData}
              onOpenReport={(uploadId) => {
                dispatch({ type: "SELECT_UPLOAD", uploadId });
                navigate("dashboard");
              }}
            />
          )}

          {route === "history" && (
            <SnapshotHistory
              uploads={state.uploads}
              activeUploadId={state.activeUploadId}
              onSelect={(uploadId) => {
                dispatch({ type: "SELECT_UPLOAD", uploadId });
                navigate("dashboard");
              }}
            />
          )}

          {route === "settings" && (
            <SettingsView
              email={state.session.user.email}
              role={activeWs.role}
              workspaceName={activeWs.name}
              members={state.members}
              agents={state.agents}
              onLogout={handleLogout}
            />
          )}

          {needsReport && !state.intelligence && !state.loading && (
            <div className="card">
              <h2 className="page-title">No Accepted Snapshot Selected</h2>
              <p className="card-sub">
                Upload a valid values-only INR .xlsx workbook or select an accepted snapshot from Snapshot History to view CFO intelligence and Business Brief.
              </p>
              <div className="btn-row">
                <button type="button" className="btn btn--primary" onClick={() => navigate("upload")}>
                  Upload Workbook
                </button>
                <button type="button" className="btn btn--secondary" onClick={() => navigate("history")}>
                  View Snapshot History
                </button>
              </div>
            </div>
          )}

          {route === "dashboard" && state.intelligence && (
            <ExecutiveDashboard intel={state.intelligence} onNavigate={navigate} />
          )}
          {route === "receivables" && state.intelligence && (
            <SideIntelligenceView side={state.intelligence.receivables} heading="Receivables Intelligence" entityLabel="Customer" />
          )}
          {route === "payables" && state.intelligence && (
            <SideIntelligenceView side={state.intelligence.payables} heading="Payables Intelligence" entityLabel="Supplier" />
          )}
          {route === "liquidity" && state.intelligence && <LiquidityView intel={state.intelligence} />}
          {route === "risks" && state.intelligence && <RisksView intel={state.intelligence} />}
          {route === "brief" && state.brief && <BriefView brief={state.brief} />}
        </main>
      </div>
    </div>
  );
}
