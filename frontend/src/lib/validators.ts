/**
 * Lightweight zero-dependency runtime validators for backend API responses (FE-F05).
 * Malformed or incompatible responses fail closed with ContractValidationError.
 */

import type {
  BusinessBriefResponse,
  CfoIntelligence,
  FinancialUploadListResponse,
  FinancialUploadSummary,
  OnboardingAgentSummary,
  OnboardingStatus,
  OnboardingWorkspaceItem,
  SessionInfo,
  SideIntelligence,
  WorkspaceAgentListResponse,
  WorkspaceAgentStatus,
  WorkspaceMember,
  WorkspaceMemberListResponse,
  WorkspaceRole,
} from "../types";

export class ContractValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ContractValidationError";
  }
}

const VALID_ROLES = new Set<string>(["owner", "admin", "analyst", "viewer"]);
const DECIMAL_RE = /^-?\d+(?:\.\d+)?$/;

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function reqStr(obj: Record<string, unknown>, key: string, ctx: string): string {
  const v = obj[key];
  if (typeof v !== "string") {
    throw new ContractValidationError(`Invalid ${ctx}: expected string field "${key}".`);
  }
  return v;
}

function reqNum(obj: Record<string, unknown>, key: string, ctx: string): number {
  const v = obj[key];
  if (typeof v !== "number" || !Number.isFinite(v)) {
    throw new ContractValidationError(`Invalid ${ctx}: expected finite number field "${key}".`);
  }
  return v;
}

function reqBool(obj: Record<string, unknown>, key: string, ctx: string): boolean {
  const v = obj[key];
  if (typeof v !== "boolean") {
    throw new ContractValidationError(`Invalid ${ctx}: expected boolean field "${key}".`);
  }
  return v;
}

function reqRole(obj: Record<string, unknown>, key: string, ctx: string): WorkspaceRole {
  const v = reqStr(obj, key, ctx);
  if (!VALID_ROLES.has(v)) {
    throw new ContractValidationError(`Invalid ${ctx}: unsupported workspace role "${v}".`);
  }
  return v as WorkspaceRole;
}

function reqDecimalStr(obj: Record<string, unknown>, key: string, ctx: string): string {
  const v = reqStr(obj, key, ctx);
  if (!DECIMAL_RE.test(v)) {
    throw new ContractValidationError(`Invalid ${ctx}: field "${key}" is not a decimal string.`);
  }
  return v;
}

function optStr(obj: Record<string, unknown>, key: string, ctx: string): string | null {
  const v = obj[key];
  if (v === null || v === undefined) return null;
  if (typeof v !== "string") {
    throw new ContractValidationError(`Invalid ${ctx}: expected string|null field "${key}".`);
  }
  return v;
}

function optDecimalStr(obj: Record<string, unknown>, key: string, ctx: string): string | null {
  const v = optStr(obj, key, ctx);
  if (v === null) return null;
  if (!DECIMAL_RE.test(v)) {
    throw new ContractValidationError(`Invalid ${ctx}: field "${key}" is not a decimal string.`);
  }
  return v;
}

export function parseSessionInfo(raw: unknown): SessionInfo {
  if (!isRecord(raw) || !isRecord(raw.user) || !isRecord(raw.session)) {
    throw new ContractValidationError("Invalid auth session response structure.");
  }
  const u = raw.user;
  const s = raw.session;
  return {
    user: {
      id: reqStr(u, "id", "auth.user"),
      email: reqStr(u, "email", "auth.user"),
      full_name: optStr(u, "full_name", "auth.user"),
      status: reqStr(u, "status", "auth.user"),
      email_verified: reqBool(u, "email_verified", "auth.user"),
    },
    session: {
      session_id: reqStr(s, "session_id", "auth.session"),
      provider_session_id: reqStr(s, "provider_session_id", "auth.session"),
      status: reqStr(s, "status", "auth.session"),
      authenticated_at: reqStr(s, "authenticated_at", "auth.session"),
      expires_at: reqStr(s, "expires_at", "auth.session"),
    },
  };
}

function parseOnboardingAgent(raw: unknown): OnboardingAgentSummary {
  if (!isRecord(raw)) throw new ContractValidationError("Invalid onboarding agent item.");
  return {
    agent_key: reqStr(raw, "agent_key", "onboarding.agent"),
    display_name: reqStr(raw, "display_name", "onboarding.agent"),
    catalogue_status: reqStr(raw, "catalogue_status", "onboarding.agent"),
    entitled: reqBool(raw, "entitled", "onboarding.agent"),
    entitlement_status: optStr(raw, "entitlement_status", "onboarding.agent"),
    execution_permitted: reqBool(raw, "execution_permitted", "onboarding.agent"),
    execution_engine_available: reqBool(raw, "execution_engine_available", "onboarding.agent"),
    can_execute: reqBool(raw, "can_execute", "onboarding.agent"),
  };
}

function parseOnboardingWorkspace(raw: unknown): OnboardingWorkspaceItem {
  if (!isRecord(raw) || !Array.isArray(raw.agents)) {
    throw new ContractValidationError("Invalid onboarding workspace item.");
  }
  const id = reqStr(raw, "id", "onboarding.workspace");
  const role = reqRole(raw, "my_role", "onboarding.workspace");
  const agents = raw.agents.map(parseOnboardingAgent);
  const cfo = agents.find((a) => a.agent_key === "cfo_agent");
  return {
    id,
    workspace_id: id,
    name: reqStr(raw, "name", "onboarding.workspace"),
    slug: reqStr(raw, "slug", "onboarding.workspace"),
    country_code: reqStr(raw, "country_code", "onboarding.workspace"),
    base_currency: reqStr(raw, "base_currency", "onboarding.workspace"),
    timezone: reqStr(raw, "timezone", "onboarding.workspace"),
    locale: reqStr(raw, "locale", "onboarding.workspace"),
    fy_start_month: reqNum(raw, "fy_start_month", "onboarding.workspace"),
    my_role: role,
    role,
    created_at: reqStr(raw, "created_at", "onboarding.workspace"),
    agents,
    cfo_agent_entitled: Boolean(cfo?.entitled),
    cfo_execution_engine_available: Boolean(cfo?.execution_engine_available),
  };
}

export function parseOnboardingStatus(raw: unknown): OnboardingStatus {
  if (!isRecord(raw) || !Array.isArray(raw.workspaces)) {
    throw new ContractValidationError("Invalid onboarding status response.");
  }
  const stage = reqStr(raw, "stage", "onboarding.status");
  if (stage !== "workspace_required" && stage !== "pending_entitlement" && stage !== "ready_for_agent_setup") {
    throw new ContractValidationError(`Invalid onboarding stage "${stage}".`);
  }
  return {
    stage,
    has_active_workspace: reqBool(raw, "has_active_workspace", "onboarding.status"),
    has_entitled_agent: reqBool(raw, "has_entitled_agent", "onboarding.status"),
    onboarding_complete: reqBool(raw, "onboarding_complete", "onboarding.status"),
    cfo_execution_engine_available: reqBool(raw, "cfo_execution_engine_available", "onboarding.status"),
    workspaces: raw.workspaces.map(parseOnboardingWorkspace),
  };
}

export function parseWorkspaceCreateResponse(raw: unknown): { workspace_id: string; created: boolean } {
  if (!isRecord(raw) || !isRecord(raw.workspace)) {
    throw new ContractValidationError("Invalid onboarding workspace creation response.");
  }
  return {
    workspace_id: reqStr(raw.workspace, "id", "onboarding.create.workspace"),
    created: reqBool(raw, "created", "onboarding.create"),
  };
}

export function parseUploadSummary(raw: unknown): FinancialUploadSummary {
  if (!isRecord(raw) || !Array.isArray(raw.issues)) {
    throw new ContractValidationError("Invalid financial upload summary.");
  }
  const st = reqStr(raw, "status", "upload");
  if (st !== "accepted" && st !== "rejected") {
    throw new ContractValidationError(`Invalid upload status "${st}".`);
  }
  return {
    upload_id: reqStr(raw, "upload_id", "upload"),
    workspace_id: reqStr(raw, "workspace_id", "upload"),
    version_number: reqNum(raw, "version_number", "upload"),
    content_sha256: reqStr(raw, "content_sha256", "upload"),
    sanitized_filename: reqStr(raw, "sanitized_filename", "upload"),
    contract_version: reqStr(raw, "contract_version", "upload"),
    parser_version: reqStr(raw, "parser_version", "upload"),
    status: st,
    report_eligible: reqBool(raw, "report_eligible", "upload"),
    is_duplicate: reqBool(raw, "is_duplicate", "upload"),
    raw_file_retained: reqBool(raw, "raw_file_retained", "upload"),
    company_id: optStr(raw, "company_id", "upload"),
    company_name: optStr(raw, "company_name", "upload"),
    as_of_date: optStr(raw, "as_of_date", "upload"),
    financial_year_start: optStr(raw, "financial_year_start", "upload"),
    currency: optStr(raw, "currency", "upload"),
    cash_and_bank: optDecimalStr(raw, "cash_and_bank", "upload"),
    income_fytd: optDecimalStr(raw, "income_fytd", "upload"),
    expense_fytd: optDecimalStr(raw, "expense_fytd", "upload"),
    gst_payable: optDecimalStr(raw, "gst_payable", "upload"),
    gst_registration_type: optStr(raw, "gst_registration_type", "upload"),
    ar_control_total: optDecimalStr(raw, "ar_control_total", "upload"),
    ap_control_total: optDecimalStr(raw, "ap_control_total", "upload"),
    ar_detail_total: reqDecimalStr(raw, "ar_detail_total", "upload"),
    ap_detail_total: reqDecimalStr(raw, "ap_detail_total", "upload"),
    ar_reconciliation_status: reqStr(raw, "ar_reconciliation_status", "upload"),
    ap_reconciliation_status: reqStr(raw, "ap_reconciliation_status", "upload"),
    ar_item_count: reqNum(raw, "ar_item_count", "upload"),
    ap_item_count: reqNum(raw, "ap_item_count", "upload"),
    ar_due_date_unknown_count: reqNum(raw, "ar_due_date_unknown_count", "upload"),
    ar_due_date_unknown_total: reqDecimalStr(raw, "ar_due_date_unknown_total", "upload"),
    ap_due_date_unknown_count: reqNum(raw, "ap_due_date_unknown_count", "upload"),
    ap_due_date_unknown_total: reqDecimalStr(raw, "ap_due_date_unknown_total", "upload"),
    uploaded_by_user_id: reqStr(raw, "uploaded_by_user_id", "upload"),
    created_at: reqStr(raw, "created_at", "upload"),
    ingestion_engine_available: reqBool(raw, "ingestion_engine_available", "upload"),
    cfo_execution_engine_available: reqBool(raw, "cfo_execution_engine_available", "upload"),
    issues: raw.issues.map((i) => {
      if (!isRecord(i)) throw new ContractValidationError("Invalid validation issue item.");
      const sev = reqStr(i, "severity", "upload.issue");
      if (sev !== "error" && sev !== "warning") {
        throw new ContractValidationError(`Invalid issue severity "${sev}".`);
      }
      return {
        severity: sev,
        code: reqStr(i, "code", "upload.issue"),
        message: reqStr(i, "message", "upload.issue"),
        source_sheet: optStr(i, "source_sheet", "upload.issue"),
        source_row: i.source_row === null || i.source_row === undefined ? null : reqNum(i, "source_row", "upload.issue"),
        field_name: optStr(i, "field_name", "upload.issue"),
      };
    }),
  };
}

export function parseUploadListResponse(raw: unknown): FinancialUploadListResponse {
  if (!isRecord(raw) || !Array.isArray(raw.uploads)) {
    throw new ContractValidationError("Invalid upload list response.");
  }
  return {
    uploads: raw.uploads.map(parseUploadSummary),
    total: reqNum(raw, "total", "upload_list"),
  };
}

export function parseMemberListResponse(raw: unknown): WorkspaceMemberListResponse {
  if (!isRecord(raw) || !Array.isArray(raw.items)) {
    throw new ContractValidationError("Invalid workspace members response.");
  }
  const items: WorkspaceMember[] = raw.items.map((m) => {
    if (!isRecord(m)) throw new ContractValidationError("Invalid workspace member item.");
    return {
      id: reqStr(m, "id", "member"),
      user_id: reqStr(m, "user_id", "member"),
      role: reqRole(m, "role", "member"),
      status: reqStr(m, "status", "member"),
      display_name: optStr(m, "display_name", "member"),
      email: optStr(m, "email", "member"),
      joined_at: reqStr(m, "joined_at", "member"),
      updated_at: reqStr(m, "updated_at", "member"),
    };
  });
  return { items, total: reqNum(raw, "total", "member_list") };
}

export function parseWorkspaceAgentListResponse(raw: unknown): WorkspaceAgentListResponse {
  if (!isRecord(raw) || !Array.isArray(raw.items)) {
    throw new ContractValidationError("Invalid workspace agents response.");
  }
  const items: WorkspaceAgentStatus[] = raw.items.map((a) => {
    if (!isRecord(a)) throw new ContractValidationError("Invalid workspace agent item.");
    return {
      agent_id: reqStr(a, "agent_id", "agent"),
      agent_key: reqStr(a, "agent_key", "agent"),
      display_name: reqStr(a, "display_name", "agent"),
      description: reqStr(a, "description", "agent"),
      catalogue_status: reqStr(a, "catalogue_status", "agent"),
      entitled: reqBool(a, "entitled", "agent"),
      execution_permitted: reqBool(a, "execution_permitted", "agent"),
      execution_engine_available: reqBool(a, "execution_engine_available", "agent"),
      can_execute: reqBool(a, "can_execute", "agent"),
      can_view_reports: reqBool(a, "can_view_reports", "agent"),
      entitlement_status: optStr(a, "entitlement_status", "agent"),
      valid_from: optStr(a, "valid_from", "agent"),
      valid_until: optStr(a, "valid_until", "agent"),
    };
  });
  return {
    workspace_id: reqStr(raw, "workspace_id", "agent_list"),
    my_role: reqStr(raw, "my_role", "agent_list"),
    items,
  };
}

function assertSideIntelligence(raw: unknown, label: string): SideIntelligence {
  if (!isRecord(raw) || !isRecord(raw.confirmed_overdue) || !isRecord(raw.due_date_unknown) || !isRecord(raw.aging_buckets) || !isRecord(raw.concentration)) {
    throw new ContractValidationError(`Invalid CFO intelligence ${label} section.`);
  }
  reqDecimalStr(raw, "total_outstanding", label);
  reqDecimalStr(raw.confirmed_overdue, "total", `${label}.confirmed_overdue`);
  reqDecimalStr(raw.due_date_unknown, "total", `${label}.due_date_unknown`);
  if (!Array.isArray(raw.concentration.top_parties) || !Array.isArray(raw.top_overdue)) {
    throw new ContractValidationError(`Invalid ${label} party or overdue list.`);
  }
  return raw as unknown as SideIntelligence;
}

export function parseCfoIntelligence(raw: unknown): CfoIntelligence {
  if (
    !isRecord(raw) ||
    !isRecord(raw.lineage) ||
    !isRecord(raw.data_quality) ||
    !isRecord(raw.cash_and_liquidity) ||
    !isRecord(raw.cash_and_liquidity.horizons) ||
    !isRecord(raw.working_capital_exposure) ||
    !isRecord(raw.fytd_performance) ||
    !isRecord(raw.statutory_exposure) ||
    !Array.isArray(raw.risks) ||
    !Array.isArray(raw.management_actions)
  ) {
    throw new ContractValidationError("Invalid CFO intelligence payload.");
  }
  reqStr(raw.lineage, "workspace_id", "intelligence.lineage");
  reqStr(raw.lineage, "upload_id", "intelligence.lineage");
  reqDecimalStr(raw.cash_and_liquidity, "reported_cash_and_bank", "intelligence.cash");
  for (const hKey of ["7d", "14d", "30d"] as const) {
    const h = raw.cash_and_liquidity.horizons[hKey];
    if (!isRecord(h)) throw new ContractValidationError(`Missing liquidity horizon ${hKey}.`);
    reqDecimalStr(h, "identified_obligations", `intelligence.horizons.${hKey}`);
    reqDecimalStr(h, "indicative_funding_gap", `intelligence.horizons.${hKey}`);
  }
  assertSideIntelligence(raw.receivables, "receivables");
  assertSideIntelligence(raw.payables, "payables");
  reqDecimalStr(raw.working_capital_exposure, "net_trade_exposure", "intelligence.wc");
  reqStr(raw, "accuracy_disclosure", "intelligence");
  return raw as unknown as CfoIntelligence;
}

export function parseBusinessBriefResponse(raw: unknown): BusinessBriefResponse {
  if (!isRecord(raw) || !isRecord(raw.lineage)) {
    throw new ContractValidationError("Invalid Business Brief response.");
  }
  reqStr(raw, "format_version", "brief");
  reqStr(raw, "markdown", "brief");
  reqStr(raw, "plain_text", "brief");
  const intelligence = parseCfoIntelligence(raw.intelligence);
  return {
    lineage: raw.lineage as unknown as BusinessBriefResponse["lineage"],
    format_version: raw.format_version as string,
    intelligence,
    markdown: raw.markdown as string,
    plain_text: raw.plain_text as string,
  };
}
