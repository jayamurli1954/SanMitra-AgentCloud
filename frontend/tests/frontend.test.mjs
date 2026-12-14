/**
 * Pure Node 24 built-in unit tests for FE-R02 (stale generation guard), FE-R03 (exact Decimal strings), and FE-03 (router).
 * Zero external test dependencies.
 */
import assert from "node:assert/strict";
import test from "node:test";
import { formatInrExact, formatPctExact, sanitizeExportFilename } from "../src/lib/format.ts";
import { parseHashRoute } from "../src/lib/router.ts";
import { INITIAL_STATE, appReducer } from "../src/lib/state.ts";

test("FE-R03: exact string-based Indian currency formatting preserves extreme Decimal precision", () => {
  assert.equal(formatInrExact("9999999999999999.99"), "\u20b99,99,99,99,99,99,99,999.99");
  assert.equal(formatInrExact("0.00"), "\u20b90.00");
  assert.equal(formatInrExact("-125000.50"), "\u2212\u20b91,25,000.50");
  assert.equal(formatInrExact("850000"), "\u20b98,50,000.00");
  assert.equal(formatInrExact(null), "Not provided");
  assert.equal(formatInrExact(null, "N/A"), "N/A");
  assert.equal(formatPctExact("39.99"), "39.99%");
  assert.equal(formatPctExact(null), "N/A");
  assert.equal(sanitizeExportFilename("../evil brief?.md"), "evil_brief_.md");
});

test("FE-03: hash router enforces strict route allowlist and blocks arbitrary redirects", () => {
  assert.deepEqual(parseHashRoute("#/receivables"), { route: "receivables", unknown: false });
  assert.deepEqual(parseHashRoute(""), { route: "dashboard", unknown: false });
  assert.deepEqual(parseHashRoute("#/https://evil.test"), { route: "dashboard", unknown: true });
  assert.deepEqual(parseHashRoute("#/token=secret"), { route: "dashboard", unknown: true });
});

test("FE-R02: reducer discards stale responses from prior workspace or generation", () => {
  const authed = appReducer(INITIAL_STATE, {
    type: "SET_AUTH",
    token: "tok",
    session: { session_id: "s1", user: { id: "u1", email: "a@b.test", full_name: "A", status: "active", email_verified: true } },
    onboarding: { stage: "ready_for_agent_setup", cfo_execution_engine_available: false, workspaces: [
      { workspace_id: "ws-1", name: "WS1", slug: "ws1", role: "owner", cfo_agent_entitled: true, cfo_execution_engine_available: false },
      { workspace_id: "ws-2", name: "WS2", slug: "ws2", role: "owner", cfo_agent_entitled: true, cfo_execution_engine_available: false },
    ] },
  });
  const oldGen = authed.generation;
  const switched = appReducer(authed, { type: "SELECT_WORKSPACE", workspaceId: "ws-2" });
  const afterStale = appReducer(switched, {
    type: "APPLY_WORKSPACE_DATA",
    generation: oldGen,
    workspaceId: "ws-1",
    uploads: [{ upload_id: "u-stale" }],
    members: [],
    agents: [],
  });
  assert.equal(afterStale.uploads.length, 0);
  assert.equal(afterStale.activeWorkspaceId, "ws-2");

  const cleared = appReducer(switched, { type: "CLEAR_ALL" });
  assert.equal(cleared.token, null);
  assert.equal(cleared.intelligence, null);
  assert.equal(cleared.brief, null);
});
