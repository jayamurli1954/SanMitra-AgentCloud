/**
 * Typed fetch API client with runtime response validation, no-store caching,
 * AbortController support, and memory-only Bearer token (FE-04/FE-05/FE-F05).
 */

import type {
  BankReconResponse,
  BoardPackResponse,
  BudgetVarianceResponse,
  BusinessBriefResponse,
  CapexAppraisalResponse,
  CfoActionListResponse,
  CfoIntelligence,
  CfoManagementAction,
  CfoSyncResult,
  CfoWarningListResponse,
  CfoWarningSignal,
  ComplianceCategory,
  ComplianceListResponse,
  ComplianceObligation,
  ComplianceStatus,
  ConcentrationHhiResponse,
  CorpFinSummaryResponse,
  CvpAnalysisResponse,
  DiagnosticReadinessResponse,
  ExpectedLossResponse,
  FinancialStatementsResponse,
  FinancialUploadListResponse,
  FinancialUploadSummary,
  GrowthValueResponse,
  MakeOrBuyResponse,
  OnboardingStatus,
  PartneringScorecardResponse,
  PerformanceKpiResponse,
  RunwaySimulationResponse,
  SessionInfo,
  TransformationRoiResponse,
  TreasuryWorkingCapitalResponse,
  TrialBalanceCheckResponse,
  WorkspaceAgentListResponse,
  WorkspaceMemberListResponse,
} from "../types";
import {
  assertReportIdentity,
  parseBusinessBriefResponse,
  parseCfoIntelligence,
  parseMemberListResponse,
  parseOnboardingStatus,
  parseSessionInfo,
  parseUploadListResponse,
  parseUploadSummary,
  parseWorkspaceAgentListResponse,
  parseWorkspaceCreateResponse,
  validateWorkbookFileSize,
} from "./validators";

export class ApiError extends Error {
  status: number;
  detail: string;
  body?: unknown;

  constructor(status: number, detail: string, body?: unknown) {
    super(detail);
    this.status = status;
    this.detail = detail;
    this.body = body;
  }
}

async function requestJson(
  path: string,
  options: {
    method?: string;
    token: string;
    body?: BodyInit;
    headers?: Record<string, string>;
    signal?: AbortSignal;
  },
): Promise<{ status: number; data: unknown }> {
  const headers: Record<string, string> = {
    Authorization: `Bearer ${options.token}`,
    ...options.headers,
  };
  const response = await fetch(path, {
    method: options.method ?? "GET",
    headers,
    body: options.body,
    signal: options.signal,
    cache: "no-store",
  });
  let parsed: unknown = null;
  try {
    parsed = await response.json();
  } catch {
    parsed = null;
  }
  if (!response.ok) {
    const detail =
      parsed && typeof parsed === "object" && "detail" in parsed && typeof (parsed as { detail: unknown }).detail === "string"
        ? (parsed as { detail: string }).detail
        : `Request failed (HTTP ${response.status})`;
    throw new ApiError(response.status, detail, parsed);
  }
  if (parsed === null) {
    throw new ApiError(response.status, "Server returned an empty or non-JSON response.");
  }
  return { status: response.status, data: parsed };
}

export async function createOrVerifySession(token: string, signal?: AbortSignal): Promise<SessionInfo> {
  const res = await requestJson("/api/v1/auth/session", { method: "POST", token, signal });
  return parseSessionInfo(res.data);
}

export async function logoutSession(token: string): Promise<{ ok: boolean }> {
  try {
    await requestJson("/api/v1/auth/logout", { method: "POST", token });
    return { ok: true };
  } catch {
    // Local session state is cleared unconditionally regardless of server logout failure.
    return { ok: false };
  }
}

export async function fetchOnboardingStatus(token: string, signal?: AbortSignal): Promise<OnboardingStatus> {
  const res = await requestJson("/api/v1/onboarding/status", { token, signal });
  return parseOnboardingStatus(res.data);
}

export async function createOnboardingWorkspace(
  token: string,
  name: string,
  slug: string,
  signal?: AbortSignal,
): Promise<{ workspace_id: string; created: boolean }> {
  const res = await requestJson("/api/v1/onboarding/workspace", {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, slug }),
    signal,
  });
  return parseWorkspaceCreateResponse(res.data);
}

export async function fetchUploads(
  token: string,
  workspaceId: string,
  options?: { limit?: number; offset?: number; signal?: AbortSignal },
): Promise<FinancialUploadListResponse> {
  const limit = Math.min(Math.max(options?.limit ?? 25, 1), 100);
  const offset = Math.max(options?.offset ?? 0, 0);
  const res = await requestJson(
    `/api/v1/workspaces/${workspaceId}/financial-ingestion/uploads?limit=${limit}&offset=${offset}`,
    { token, signal: options?.signal },
  );
  return parseUploadListResponse(res.data);
}

export async function downloadTemplateBlob(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<Blob> {
  const response = await fetch(`/api/v1/workspaces/${workspaceId}/financial-ingestion/template`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    signal,
  });
  if (!response.ok) {
    throw new ApiError(response.status, `Template download failed (HTTP ${response.status})`);
  }
  return response.blob();
}

function sanitizeHeaderFilename(name: string): string {
  const base = name.replace(/\\/g, "/").split("/").pop() ?? "upload.xlsx";
  // HTTP fetch headers must contain only ISO-8859-1 characters; restrict to printable ASCII safe set.
  const ascii = base.replace(/[^\x20-\x7e]/g, "_").replace(/[\r\n"]/g, "_").trim();
  return (ascii || "upload.xlsx").slice(0, 255);
}

export async function uploadFinancialWorkbook(
  token: string,
  workspaceId: string,
  file: File,
  signal?: AbortSignal,
): Promise<{ status: number; summary: FinancialUploadSummary }> {
  const response = await fetch(`/api/v1/workspaces/${workspaceId}/financial-ingestion/uploads`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "X-Filename": sanitizeHeaderFilename(file.name),
    },
    body: file,
    signal,
    cache: "no-store",
  });
  let parsed: unknown = null;
  try {
    parsed = await response.json();
  } catch {
    parsed = null;
  }
  // Backend returns 201 (accepted), 200 (idempotent duplicate), or 422 (persisted rejected FinancialUploadSummary).
  if (
    response.status === 200 ||
    response.status === 201 ||
    (response.status === 422 && parsed && typeof parsed === "object" && "upload_id" in parsed)
  ) {
    return { status: response.status, summary: parseUploadSummary(parsed) };
  }
  const detail =
    parsed && typeof parsed === "object" && "detail" in parsed && typeof (parsed as { detail: unknown }).detail === "string"
      ? (parsed as { detail: string }).detail
      : response.status === 413
        ? "Uploaded workbook exceeds the 5 MiB limit."
        : `Upload failed (HTTP ${response.status})`;
  throw new ApiError(response.status, detail, parsed);
}

export async function fetchCfoIntelligence(
  token: string,
  workspaceId: string,
  uploadId: string,
  signal?: AbortSignal,
): Promise<CfoIntelligence> {
  const res = await requestJson(
    `/api/v1/workspaces/${workspaceId}/cfo/uploads/${uploadId}/intelligence`,
    { token, signal },
  );
  const intel = parseCfoIntelligence(res.data);
  assertReportIdentity(workspaceId, uploadId, intel);
  return intel;
}

export async function fetchBusinessBrief(
  token: string,
  workspaceId: string,
  uploadId: string,
  signal?: AbortSignal,
): Promise<BusinessBriefResponse> {
  const res = await requestJson(
    `/api/v1/workspaces/${workspaceId}/cfo/uploads/${uploadId}/business-brief`,
    { token, signal },
  );
  const brief = parseBusinessBriefResponse(res.data);
  assertReportIdentity(workspaceId, uploadId, brief.intelligence);
  return brief;
}

export async function fetchWorkspaceMembers(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<WorkspaceMemberListResponse> {
  const res = await requestJson(
    `/api/v1/workspaces/${workspaceId}/members?limit=100`,
    { token, signal },
  );
  return parseMemberListResponse(res.data);
}

export async function fetchWorkspaceAgents(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<WorkspaceAgentListResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/agents`, { token, signal });
  return parseWorkspaceAgentListResponse(res.data);
}

export async function syncWarningsAndActions(
  token: string,
  workspaceId: string,
  uploadId: string,
): Promise<CfoSyncResult> {
  const res = await requestJson(
    `/api/v1/workspaces/${workspaceId}/cfo/uploads/${uploadId}/sync-warnings-actions`,
    { method: "POST", token },
  );
  return res.data as CfoSyncResult;
}

export async function fetchWarnings(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<CfoWarningListResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/warnings`, { token, signal });
  return res.data as CfoWarningListResponse;
}

export async function acknowledgeWarning(
  token: string,
  workspaceId: string,
  warningId: string,
): Promise<CfoWarningSignal> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/warnings/${warningId}/acknowledge`, {
    method: "POST",
    token,
  });
  return res.data as CfoWarningSignal;
}

export async function fetchActions(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<CfoActionListResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/actions`, { token, signal });
  return res.data as CfoActionListResponse;
}

export async function decideActionRecommendation(
  token: string,
  workspaceId: string,
  actionId: string,
  recommendationState: CfoManagementAction["recommendation_state"],
  reason: string,
): Promise<CfoManagementAction> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/actions/${actionId}/decision`, {
    method: "PATCH",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ recommendation_state: recommendationState, reason }),
  });
  return res.data as CfoManagementAction;
}

export async function transitionActionTask(
  token: string,
  workspaceId: string,
  actionId: string,
  taskState: CfoManagementAction["task_state"],
  reason: string,
  extra?: { owner_user_id?: string; evidence_reference?: string },
): Promise<CfoManagementAction> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/actions/${actionId}/transition`, {
    method: "PATCH",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task_state: taskState, reason, ...extra }),
  });
  return res.data as CfoManagementAction;
}

export async function fetchTreasuryWorkingCapital(
  token: string,
  workspaceId: string,
  uploadId: string,
  params?: {
    minimum_cash_buffer?: string;
    period_days?: number;
    annual_credit_sales?: string;
    annual_credit_purchases?: string;
    annual_cogs?: string;
    inventory_value?: string;
  },
): Promise<TreasuryWorkingCapitalResponse> {
  const qs = new URLSearchParams();
  if (params?.minimum_cash_buffer) qs.set("minimum_cash_buffer", params.minimum_cash_buffer);
  if (params?.period_days) qs.set("period_days", String(params.period_days));
  if (params?.annual_credit_sales) qs.set("annual_credit_sales", params.annual_credit_sales);
  if (params?.annual_credit_purchases) qs.set("annual_credit_purchases", params.annual_credit_purchases);
  if (params?.annual_cogs) qs.set("annual_cogs", params.annual_cogs);
  if (params?.inventory_value) qs.set("inventory_value", params.inventory_value);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await requestJson(
    `/api/v1/workspaces/${workspaceId}/cfo/uploads/${uploadId}/treasury-working-capital${suffix}`,
    { token },
  );
  return res.data as TreasuryWorkingCapitalResponse;
}

export async function calculateBudgetVariance(
  token: string,
  workspaceId: string,
  lines: Array<{
    category: string;
    direction: "higher_is_better" | "lower_is_better";
    budget_amount: string;
    actual_amount: string;
    remaining_forecast_amount?: string;
  }>,
): Promise<BudgetVarianceResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/planning/variance`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", lines }),
  });
  return res.data as BudgetVarianceResponse;
}

export async function calculatePerformanceKpis(
  token: string,
  workspaceId: string,
  inputs: Record<string, string | undefined>,
): Promise<PerformanceKpiResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/performance/kpis`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...inputs }),
  });
  return res.data as PerformanceKpiResponse;
}

export async function calculateCvp(
  token: string,
  workspaceId: string,
  inputs: {
    selling_price_per_unit: string;
    variable_cost_per_unit: string;
    fixed_costs: string;
    units_sold?: string;
  },
): Promise<CvpAnalysisResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/cost/cvp`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...inputs }),
  });
  return res.data as CvpAnalysisResponse;
}

export async function calculateMakeOrBuy(
  token: string,
  workspaceId: string,
  inputs: {
    volume_units: string;
    make_fixed_cost: string;
    make_variable_cost_per_unit: string;
    buy_unit_price: string;
    make_opportunity_cost?: string;
    buy_fixed_setup_cost?: string;
    avoidable_fixed_cost?: string;
  },
): Promise<MakeOrBuyResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/strategy/make-or-buy`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...inputs }),
  });
  return res.data as MakeOrBuyResponse;
}

export async function calculateCapexAppraisal(
  token: string,
  workspaceId: string,
  inputs: {
    initial_outlay: string;
    discount_rate_pct: string;
    cash_flows: string[];
    terminal_net_cash?: string;
  },
): Promise<CapexAppraisalResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/capex/appraisal`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...inputs }),
  });
  return res.data as CapexAppraisalResponse;
}

export async function calculateCorpFinSummary(
  token: string,
  workspaceId: string,
  inputs: Record<string, string | undefined>,
): Promise<CorpFinSummaryResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/corporate-finance/summary`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...inputs }),
  });
  return res.data as CorpFinSummaryResponse;
}

export async function calculateConcentrationHhi(
  token: string,
  workspaceId: string,
  exposures: Array<{ counterparty: string; amount: string }>,
): Promise<ConcentrationHhiResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/risk/concentration-hhi`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", exposures }),
  });
  return res.data as ConcentrationHhiResponse;
}

export async function calculateExpectedLoss(
  token: string,
  workspaceId: string,
  scenarios: Array<{ scenario: string; probability: string; loss_amount: string }>,
): Promise<ExpectedLossResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/risk/expected-loss`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", scenarios }),
  });
  return res.data as ExpectedLossResponse;
}

export async function calculateGrowthValue(
  token: string,
  workspaceId: string,
  inputs: Record<string, string | undefined>,
): Promise<GrowthValueResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/growth/value`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...inputs }),
  });
  return res.data as GrowthValueResponse;
}

export async function fetchBoardPack(
  token: string,
  workspaceId: string,
  uploadId: string,
  minimumCashBuffer?: string,
): Promise<BoardPackResponse> {
  const qs = minimumCashBuffer ? `?minimum_cash_buffer=${encodeURIComponent(minimumCashBuffer)}` : "";
  const res = await requestJson(
    `/api/v1/workspaces/${workspaceId}/cfo/uploads/${uploadId}/board-pack${qs}`,
    { token },
  );
  return res.data as BoardPackResponse;
}

export async function fetchComplianceObligations(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<ComplianceListResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/compliance/obligations`, {
    token,
    signal,
  });
  return res.data as ComplianceListResponse;
}

export async function createComplianceObligation(
  token: string,
  workspaceId: string,
  body: {
    category: ComplianceCategory;
    title: string;
    period_label: string;
    authority_or_form?: string;
    due_date?: string;
    estimated_exposure_amount?: string;
  },
): Promise<ComplianceObligation> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/compliance/obligations`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.data as ComplianceObligation;
}

export async function updateComplianceObligation(
  token: string,
  workspaceId: string,
  obligationId: string,
  body: { status?: ComplianceStatus; evidence_reference?: string },
): Promise<ComplianceObligation> {
  const res = await requestJson(
    `/api/v1/workspaces/${workspaceId}/cfo/compliance/obligations/${obligationId}`,
    {
      method: "PATCH",
      token,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
  );
  return res.data as ComplianceObligation;
}

export async function calculateTransformationRoi(
  token: string,
  workspaceId: string,
  inputs: Record<string, string | undefined>,
): Promise<TransformationRoiResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/transformation/roi`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...inputs }),
  });
  return res.data as TransformationRoiResponse;
}

export async function calculatePartneringScorecard(
  token: string,
  workspaceId: string,
  metrics: Array<{
    department: string;
    metric_name: string;
    direction: "higher_is_better" | "lower_is_better";
    target_value: string;
    actual_value: string;
  }>,
): Promise<PartneringScorecardResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/partnering/scorecard`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ metrics }),
  });
  return res.data as PartneringScorecardResponse;
}

export async function evaluateDiagnosticReadiness(
  token: string,
  workspaceId: string,
  body: {
    company_name: string;
    diagnostic_depth: "essential" | "comprehensive" | "strategic";
    datasets: Array<{
      dataset_name: string;
      has_source_evidence: boolean;
      reconciled: boolean;
      is_fresh: boolean;
      has_critical_blocker?: boolean;
    }>;
  },
): Promise<DiagnosticReadinessResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/diagnostics/readiness`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.data as DiagnosticReadinessResponse;
}

export async function checkTrialBalance(
  token: string,
  workspaceId: string,
  lines: Array<{
    account_code: string;
    account_name: string;
    debit: string;
    credit: string;
    account_type?: string;
  }>,
): Promise<TrialBalanceCheckResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/accounting/trial-balance-check`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", lines }),
  });
  return res.data as TrialBalanceCheckResponse;
}

export async function runBankReconciliation(
  token: string,
  workspaceId: string,
  body: {
    book_balance: string;
    bank_statement_balance: string;
    deposits_in_transit?: string;
    unpresented_cheques?: string;
    bank_charges_unrecorded?: string;
    direct_credits_unrecorded?: string;
  },
): Promise<BankReconResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/accounting/bank-reconciliation`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...body }),
  });
  return res.data as BankReconResponse;
}

export async function generateFinancialStatementsFromXlsx(
  token: string,
  workspaceId: string,
  file: File,
): Promise<FinancialStatementsResponse> {
  if (file.size === 0) {
    throw new ApiError(422, "Uploaded file is empty.");
  }
  if (file.size > MAX_UPLOAD_BYTES_CLIENT) {
    throw new ApiError(413, "Uploaded workbook exceeds the 5 MiB limit.");
  }
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/accounting/financial-statements-upload`, {
    method: "POST",
    token,
    headers: {
      "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "X-Filename": sanitizeHeaderFilename(file.name),
    },
    body: file,
  });
  return res.data as FinancialStatementsResponse;
}

export async function generateFinancialStatementsFromLines(
  token: string,
  workspaceId: string,
  companyName: string,
  lines: Array<{
    account_code: string;
    account_name: string;
    account_type: string;
    subtype: string;
    debit: string;
    credit: string;
  }>,
): Promise<FinancialStatementsResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/accounting/financial-statements`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ company_name: companyName, currency: "INR", lines }),
  });
  return res.data as FinancialStatementsResponse;
}

export async function simulateRunway(
  token: string,
  workspaceId: string,
  payload: {
    snapshot_id?: string | null;
    currency?: string;
    current_cash: string;
    monthly_revenue: string;
    monthly_opex: string;
    overdue_ar?: string;
    delta_monthly_opex?: string;
    ar_collection_pct?: string;
    mom_revenue_growth_pct?: string;
    horizon_months?: number;
  },
): Promise<RunwaySimulationResponse> {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/cfo/simulate`, {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return res.data as RunwaySimulationResponse;
}
