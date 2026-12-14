/**
 * Pure Node 24 built-in unit tests for Phase 3E frontend acceptance (zero external test dependencies).
 * Covers FE-R02, FE-R03, FE-03, FE-F01, FE-F02, FE-F03, FE-F05, and FE-F06 filename sanitization.
 */
import assert from "node:assert/strict";
import test from "node:test";
import { formatInrExact, formatPctExact, sanitizeExportFilename } from "../src/lib/format.ts";
import { parseHashRoute } from "../src/lib/router.ts";
import {
  INITIAL_STATE,
  appReducer,
  buildUploadContextKey,
  classifyAuthFailure,
  deriveCustomerState,
} from "../src/lib/state.ts";
import {
  ContractValidationError,
  parseMemberListResponse,
  parseOnboardingStatus,
  parseSessionInfo,
  parseWorkspaceAgentListResponse,
} from "../src/lib/validators.ts";

function makeSession(sessionId = "s1") {
  return {
    user: {
      id: "u1",
      email: "owner@example.test",
      full_name: "Owner",
      status: "active",
      email_verified: true,
    },
    session: {
      session_id: sessionId,
      provider_session_id: "ps-1",
      status: "active",
      authenticated_at: "2026-12-14T10:00:00Z",
      expires_at: "2026-12-14T11:00:00Z",
    },
  };
}

function makeWorkspace(id, name, role = "owner", entitled = true) {
  return {
    id,
    workspace_id: id,
    name,
    slug: id,
    country_code: "IN",
    base_currency: "INR",
    timezone: "Asia/Kolkata",
    locale: "en-IN",
    fy_start_month: 4,
    my_role: role,
    role,
    created_at: "2026-12-14T10:00:00Z",
    agents: [
      {
        agent_key: "cfo_agent",
        display_name: "CFO Agent",
        catalogue_status: "active",
        entitled,
        entitlement_status: entitled ? "trial" : null,
        execution_permitted: entitled && role !== "viewer",
        execution_engine_available: false,
        can_execute: false,
      },
    ],
    cfo_agent_entitled: entitled,
    cfo_execution_engine_available: false,
  };
}

function makeOnboarding(workspaces) {
  return {
    stage: workspaces.length === 0 ? "workspace_required" : workspaces.some((w) => w.cfo_agent_entitled) ? "ready_for_agent_setup" : "pending_entitlement",
    has_active_workspace: workspaces.length > 0,
    has_entitled_agent: workspaces.some((w) => w.cfo_agent_entitled),
    onboarding_complete: workspaces.some((w) => w.cfo_agent_entitled),
    cfo_execution_engine_available: false,
    workspaces,
  };
}

test("FE-R03: exact string-based INR formatting preserves extreme Decimal precision & missing vs zero", () => {
  assert.equal(formatInrExact("9999999999999999.99"), "\u20b99,99,99,99,99,99,99,999.99");
  assert.equal(formatInrExact("0.00"), "\u20b90.00");
  assert.equal(formatInrExact("-125000.50"), "\u2212\u20b91,25,000.50");
  assert.equal(formatInrExact("850000"), "\u20b98,50,000.00");
  assert.equal(formatInrExact(null), "Not provided");
  assert.equal(formatInrExact(null, "N/A"), "N/A");
  assert.equal(formatPctExact("39.99"), "39.99%");
  assert.equal(formatPctExact("0.00"), "0.00%");
  assert.equal(formatPctExact(null), "N/A");
});

test("FE-F06: export filename sanitization strips traversal and unsafe characters", () => {
  assert.equal(sanitizeExportFilename("../evil brief?.md"), "evil_brief_.md");
  assert.equal(sanitizeExportFilename("..\\..\\secret\\brief:2026.md"), "secret_brief_2026.md");
  assert.equal(sanitizeExportFilename("sanmitra_cfo_brief_CO1_2026-12-14_v1.md"), "sanmitra_cfo_brief_CO1_2026-12-14_v1.md");
});

test("FE-03: hash router enforces strict route allowlist and blocks arbitrary redirects", () => {
  assert.deepEqual(parseHashRoute("#/receivables"), { route: "receivables", unknown: false });
  assert.deepEqual(parseHashRoute(""), { route: "dashboard", unknown: false });
  assert.deepEqual(parseHashRoute("#/https://evil.test"), { route: "dashboard", unknown: true });
  assert.deepEqual(parseHashRoute("#/token=secret"), { route: "dashboard", unknown: true });
  assert.deepEqual(parseHashRoute("#/upload"), { route: "upload", unknown: false });
});

test("FE-F01: upload context key isolates state across session, workspace, role, and entitlement", () => {
  const k1 = buildUploadContextKey("s1", "ws-a", "owner", true);
  assert.notEqual(k1, buildUploadContextKey("s2", "ws-a", "owner", true));
  assert.notEqual(k1, buildUploadContextKey("s1", "ws-b", "owner", true));
  assert.notEqual(k1, buildUploadContextKey("s1", "ws-a", "viewer", true));
  assert.notEqual(k1, buildUploadContextKey("s1", "ws-a", "owner", false));
});

test("FE-F02: reducer discards stale success and error callbacks across session/workspace/request changes", () => {
  const authed = appReducer(INITIAL_STATE, {
    type: "SET_AUTH",
    token: "tok-1",
    session: makeSession("s1"),
    onboarding: makeOnboarding([makeWorkspace("ws-1", "Company A"), makeWorkspace("ws-2", "Company B")]),
  });
  const sGen1 = authed.sessionGeneration;
  const g1 = authed.generation;

  const switched = appReducer(authed, { type: "SELECT_WORKSPACE", workspaceId: "ws-2" });
  const afterStaleSuccess = appReducer(switched, {
    type: "APPLY_UPLOADS_DATA",
    sessionGeneration: sGen1,
    generation: g1,
    requestId: 1,
    workspaceId: "ws-1",
    uploads: [{ upload_id: "u-stale", status: "accepted", report_eligible: true }],
    total: 1,
    offset: 0,
  });
  assert.equal(afterStaleSuccess.uploads.length, 0);
  assert.equal(afterStaleSuccess.activeWorkspaceId, "ws-2");

  const afterStaleError = appReducer(switched, {
    type: "APPLY_UPLOADS_ERROR",
    sessionGeneration: sGen1,
    generation: g1,
    requestId: 2,
    workspaceId: "ws-1",
    error: "Stale error should be ignored",
    revoked: true,
  });
  assert.equal(afterStaleError.accessRevoked, false);
  assert.equal(afterStaleError.error, null);

  // Concurrent request ordering within the same workspace: older requestId cannot overwrite newer one.
  const newerApplied = appReducer(switched, {
    type: "APPLY_UPLOADS_DATA",
    sessionGeneration: switched.sessionGeneration,
    generation: switched.generation,
    requestId: 5,
    workspaceId: "ws-2",
    uploads: [{ upload_id: "u-new", status: "accepted", report_eligible: true }],
    total: 1,
    offset: 0,
  });
  const olderArrivedLate = appReducer(newerApplied, {
    type: "APPLY_UPLOADS_DATA",
    sessionGeneration: switched.sessionGeneration,
    generation: switched.generation,
    requestId: 4,
    workspaceId: "ws-2",
    uploads: [{ upload_id: "u-old", status: "accepted", report_eligible: true }],
    total: 1,
    offset: 0,
  });
  assert.equal(olderArrivedLate.uploads[0].upload_id, "u-new");

  // Logout clears everything and blocks late responses from prior session.
  const loggedOut = appReducer(newerApplied, { type: "CLEAR_ALL" });
  const afterLogoutStale = appReducer(loggedOut, {
    type: "APPLY_UPLOADS_DATA",
    sessionGeneration: sGen1,
    generation: newerApplied.generation,
    requestId: 99,
    workspaceId: "ws-2",
    uploads: [{ upload_id: "u-leak", status: "accepted", report_eligible: true }],
    total: 1,
    offset: 0,
  });
  assert.equal(afterLogoutStale.token, null);
  assert.equal(afterLogoutStale.uploads.length, 0);
});

test("FE-F02: onboarding revalidation clears financial state when entitlement or workspace is revoked", () => {
  const authed = appReducer(INITIAL_STATE, {
    type: "SET_AUTH",
    token: "tok-1",
    session: makeSession("s1"),
    onboarding: makeOnboarding([makeWorkspace("ws-1", "Company A", "owner", true)]),
  });
  const withUploads = appReducer(authed, {
    type: "APPLY_UPLOADS_DATA",
    sessionGeneration: authed.sessionGeneration,
    generation: authed.generation,
    requestId: 1,
    workspaceId: "ws-1",
    uploads: [{ upload_id: "u-1", status: "accepted", report_eligible: true }],
    total: 1,
    offset: 0,
  });
  const revoked = appReducer(withUploads, {
    type: "UPDATE_ONBOARDING",
    sessionGeneration: authed.sessionGeneration,
    onboarding: makeOnboarding([makeWorkspace("ws-1", "Company A", "owner", false)]),
  });
  assert.equal(revoked.uploads.length, 0);
  assert.equal(revoked.activeUploadId, null);
  assert.equal(revoked.accessRevoked, true);
  assert.equal(deriveCustomerState(revoked), "access_revoked");
});

test("FE-F03: customer state derivation and auth error classification", () => {
  assert.equal(deriveCustomerState(INITIAL_STATE), "unauthenticated");
  assert.equal(deriveCustomerState({ ...INITIAL_STATE, sessionExpired: true }), "session_expired");
  assert.equal(classifyAuthFailure(401, "financial_report"), "session_expired");
  assert.equal(classifyAuthFailure(403, "financial_report"), "access_revoked");
  assert.equal(classifyAuthFailure(404, "financial_report"), "missing_resource");
  assert.equal(classifyAuthFailure(404, "workspace_meta"), "access_revoked");
  assert.equal(classifyAuthFailure(503, "financial_list"), "service_unavailable");

  const noWs = appReducer(INITIAL_STATE, {
    type: "SET_AUTH",
    token: "tok",
    session: makeSession(),
    onboarding: makeOnboarding([]),
  });
  assert.equal(deriveCustomerState(noWs), "workspace_required");

  const pending = appReducer(INITIAL_STATE, {
    type: "SET_AUTH",
    token: "tok",
    session: makeSession(),
    onboarding: makeOnboarding([makeWorkspace("ws-1", "Pending Co", "owner", false)]),
  });
  assert.equal(deriveCustomerState(pending), "pending_entitlement");

  const ready = appReducer(INITIAL_STATE, {
    type: "SET_AUTH",
    token: "tok",
    session: makeSession(),
    onboarding: makeOnboarding([makeWorkspace("ws-1", "Ready Co", "viewer", true)]),
  });
  assert.equal(deriveCustomerState(ready), "entitled_ready");

  // Never-entitled workspace metadata (entitlement_status: null) stays pending_entitlement, NOT access_revoked.
  const pendingMeta = appReducer(pending, {
    type: "APPLY_META_DATA",
    sessionGeneration: pending.sessionGeneration,
    generation: pending.generation,
    requestId: 1,
    workspaceId: "ws-1",
    members: [],
    membersTotal: 0,
    agents: [
      {
        agent_id: "a1",
        agent_key: "cfo_agent",
        display_name: "CFO Agent",
        description: "desc",
        catalogue_status: "active",
        entitled: false,
        execution_permitted: false,
        execution_engine_available: false,
        can_execute: false,
        can_view_reports: false,
        entitlement_status: null,
        valid_from: null,
        valid_until: null,
      },
    ],
  });
  assert.equal(pendingMeta.accessRevoked, false);
  assert.equal(deriveCustomerState(pendingMeta), "pending_entitlement");
});

test("FE-F05: runtime validators match real backend Pydantic schemas and fail closed on invalid payloads", () => {
  const parsedSession = parseSessionInfo(makeSession("sess-abc"));
  assert.equal(parsedSession.session.session_id, "sess-abc");
  assert.throws(() => parseSessionInfo({ session_id: "flat", user: makeSession().user }), ContractValidationError);

  const rawOnboarding = {
    stage: "pending_entitlement",
    has_active_workspace: true,
    has_entitled_agent: false,
    onboarding_complete: false,
    cfo_execution_engine_available: false,
    workspaces: [
      {
        id: "ws-1",
        name: "Test Co",
        slug: "test-co",
        country_code: "IN",
        base_currency: "INR",
        timezone: "Asia/Kolkata",
        locale: "en-IN",
        fy_start_month: 4,
        my_role: "owner",
        created_at: "2026-12-14T10:00:00Z",
        agents: [],
      },
    ],
  };
  const onb = parseOnboardingStatus(rawOnboarding);
  assert.equal(onb.workspaces[0].workspace_id, "ws-1");
  assert.equal(onb.workspaces[0].role, "owner");
  assert.throws(() => parseOnboardingStatus({ stage: "invalid", workspaces: [] }), ContractValidationError);

  const members = parseMemberListResponse({
    items: [
      {
        id: "m1",
        user_id: "u1",
        role: "owner",
        status: "active",
        display_name: "Founder",
        email: "founder@example.test",
        joined_at: "2026-12-14T10:00:00Z",
        updated_at: "2026-12-14T10:00:00Z",
      },
    ],
    total: 1,
  });
  assert.equal(members.items.length, 1);
  assert.throws(() => parseMemberListResponse({ members: [] }), ContractValidationError);

  const agents = parseWorkspaceAgentListResponse({
    workspace_id: "ws-1",
    my_role: "owner",
    items: [
      {
        agent_id: "a1",
        agent_key: "cfo_agent",
        display_name: "CFO Agent",
        description: "desc",
        catalogue_status: "active",
        entitled: true,
        execution_permitted: true,
        execution_engine_available: false,
        can_execute: false,
        can_view_reports: true,
        entitlement_status: "trial",
        valid_from: null,
        valid_until: null,
      },
    ],
  });
  assert.equal(agents.items[0].agent_key, "cfo_agent");
  assert.throws(() => parseWorkspaceAgentListResponse({ agents: [] }), ContractValidationError);
});
