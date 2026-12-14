/** Exact TypeScript contracts matching SanMitra AgentCloud backend Pydantic schemas (FE-F05). */

export type WorkspaceRole = "owner" | "admin" | "analyst" | "viewer";

export type RouteId =
  | "dashboard"
  | "upload"
  | "history"
  | "receivables"
  | "payables"
  | "liquidity"
  | "risks"
  | "brief"
  | "settings";

export type CustomerAccessState =
  | "unauthenticated"
  | "workspace_required"
  | "pending_entitlement"
  | "entitled_ready"
  | "access_revoked"
  | "session_expired"
  | "service_unavailable";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string | null;
  status: string;
  email_verified: boolean;
}

export interface AuthSessionDetails {
  session_id: string;
  provider_session_id: string;
  status: string;
  authenticated_at: string;
  expires_at: string;
}

/** Matches backend AuthSessionEstablishmentResponse (POST /api/v1/auth/session). */
export interface SessionInfo {
  user: AuthUser;
  session: AuthSessionDetails;
}

/** Matches backend OnboardingAgentSummary. */
export interface OnboardingAgentSummary {
  agent_key: string;
  display_name: string;
  catalogue_status: string;
  entitled: boolean;
  entitlement_status: string | null;
  execution_permitted: boolean;
  execution_engine_available: boolean;
  can_execute: boolean;
}

/** Matches backend OnboardingWorkspaceSummary. */
export interface OnboardingWorkspaceSummary {
  id: string;
  name: string;
  slug: string;
  country_code: string;
  base_currency: string;
  timezone: string;
  locale: string;
  fy_start_month: number;
  my_role: WorkspaceRole;
  created_at: string;
  agents: OnboardingAgentSummary[];
}

/** Derived convenience view of an onboarding workspace for the UI. */
export interface OnboardingWorkspaceItem extends OnboardingWorkspaceSummary {
  workspace_id: string;
  role: WorkspaceRole;
  cfo_agent_entitled: boolean;
  cfo_execution_engine_available: boolean;
}

/** Matches backend OnboardingStatusResponse (GET /api/v1/onboarding/status). */
export interface OnboardingStatus {
  stage: "workspace_required" | "pending_entitlement" | "ready_for_agent_setup";
  has_active_workspace: boolean;
  has_entitled_agent: boolean;
  onboarding_complete: boolean;
  cfo_execution_engine_available: boolean;
  workspaces: OnboardingWorkspaceItem[];
}

export interface ValidationIssue {
  severity: "error" | "warning";
  code: string;
  message: string;
  source_sheet: string | null;
  source_row: number | null;
  field_name: string | null;
}

export interface FinancialUploadSummary {
  upload_id: string;
  workspace_id: string;
  version_number: number;
  content_sha256: string;
  sanitized_filename: string;
  contract_version: string;
  parser_version: string;
  status: "accepted" | "rejected";
  report_eligible: boolean;
  is_duplicate: boolean;
  raw_file_retained: boolean;
  company_id: string | null;
  company_name: string | null;
  as_of_date: string | null;
  financial_year_start: string | null;
  currency: string | null;
  cash_and_bank: string | null;
  income_fytd: string | null;
  expense_fytd: string | null;
  gst_payable: string | null;
  gst_registration_type: string | null;
  ar_control_total: string | null;
  ap_control_total: string | null;
  ar_detail_total: string;
  ap_detail_total: string;
  ar_reconciliation_status: string;
  ap_reconciliation_status: string;
  ar_item_count: number;
  ap_item_count: number;
  ar_due_date_unknown_count: number;
  ar_due_date_unknown_total: string;
  ap_due_date_unknown_count: number;
  ap_due_date_unknown_total: string;
  uploaded_by_user_id: string;
  created_at: string;
  ingestion_engine_available: boolean;
  cfo_execution_engine_available: boolean;
  issues: ValidationIssue[];
}

export interface FinancialUploadListResponse {
  uploads: FinancialUploadSummary[];
  total: number;
}

export interface AgingBucket {
  label: string;
  count: number;
  total: string;
}

export interface SideIntelligence {
  total_outstanding: string;
  item_count: number;
  confirmed_overdue: { count: number; total: string; share_pct: string | null };
  due_today: { count: number; total: string };
  not_yet_due: { count: number; total: string };
  due_date_unknown: { count: number; total: string; share_pct: string | null };
  aging_buckets: {
    "1_30": AgingBucket;
    "31_60": AgingBucket;
    "61_90": AgingBucket;
    "91_plus": AgingBucket;
  };
  upcoming_horizons: Record<
    "7d" | "14d" | "30d",
    { horizon_days: number; count: number; total: string; definition: string }
  >;
  concentration: {
    basis: string;
    disclosure: string;
    party_count: number;
    top_1_share_pct: string | null;
    top_3_share_pct: string | null;
    top_5_share_pct: string | null;
    top_parties: Array<{ party: string; amount: string; share_pct: string | null }>;
  };
  top_overdue: Array<{
    party: string;
    bill_no: string;
    due_date: string | null;
    days_overdue: number;
    amount: string;
    source_sheet: string;
    source_row: number;
  }>;
}

export interface LiquidityHorizon {
  horizon_days: number;
  identified_obligations: string;
  components: {
    overdue_payables: string;
    payables_due_today: string;
    future_payables_in_horizon: string;
  };
  scheduled_receivables_in_horizon: string;
  cash_coverage_ratio: string | null;
  cash_coverage_pct: string | null;
  indicative_funding_gap: string;
}

export interface CfoRisk {
  code: string;
  severity: "high" | "medium" | "low" | "info";
  observed_value: string;
  threshold: string;
  explanation: string;
  policy_note: string;
}

export interface ManagementAction {
  priority: "high" | "medium" | "low";
  code: string;
  action: string;
}

export interface CfoIntelligence {
  lineage: {
    workspace_id: string;
    upload_id: string;
    upload_version: number;
    content_sha256: string;
    contract_version: string;
    parser_version: string;
    company_id: string;
    company_name: string;
    as_of_date: string;
    financial_year_start: string | null;
    currency: string;
    evaluation_date: string;
    is_historical_eval_override: boolean;
    utc_current_date: string;
    intelligence_engine_version: string;
    risk_policy_version: string;
    business_brief_version: string;
  };
  data_quality: {
    ar_reconciliation_status: string;
    ap_reconciliation_status: string;
    reconciliation_note: string;
    staleness_days: number;
    historical_staleness_days: number;
    current_staleness_days: number;
    is_future_dated_snapshot: boolean;
    is_currently_future_dated_snapshot: boolean;
    is_historical_eval_override: boolean;
    unsupported_transactions_note: string;
  };
  cash_and_liquidity: {
    reported_cash_and_bank: string;
    disclaimer: string;
    horizons: Record<"7d" | "14d" | "30d", LiquidityHorizon>;
  };
  receivables: SideIntelligence;
  payables: SideIntelligence;
  working_capital_exposure: { net_trade_exposure: string; note: string };
  fytd_performance: {
    available: boolean;
    income_fytd: string | null;
    expense_fytd: string | null;
    indicative_surplus_deficit: string | null;
    indicative_margin_pct: string | null;
    label: string;
  };
  statutory_exposure: {
    gst_payable: string | null;
    gst_registration_type: string | null;
    note: string;
  };
  risks: CfoRisk[];
  management_actions: ManagementAction[];
  unsupported_metrics_excluded: string[];
  accuracy_disclosure: string;
}

export interface BusinessBriefResponse {
  lineage: CfoIntelligence["lineage"];
  format_version: string;
  intelligence: CfoIntelligence;
  markdown: string;
  plain_text: string;
}

/** Matches backend MemberResponse. */
export interface WorkspaceMember {
  id: string;
  user_id: string;
  role: WorkspaceRole;
  status: string;
  display_name: string | null;
  email: string | null;
  joined_at: string;
  updated_at: string;
}

/** Matches backend MemberListResponse. */
export interface WorkspaceMemberListResponse {
  items: WorkspaceMember[];
  total: number;
}

/** Matches backend WorkspaceAgentItem. */
export interface WorkspaceAgentStatus {
  agent_id: string;
  agent_key: string;
  display_name: string;
  description: string;
  catalogue_status: string;
  entitled: boolean;
  execution_permitted: boolean;
  execution_engine_available: boolean;
  can_execute: boolean;
  can_view_reports: boolean;
  entitlement_status: string | null;
  valid_from: string | null;
  valid_until: string | null;
}

/** Matches backend WorkspaceAgentListResponse. */
export interface WorkspaceAgentListResponse {
  workspace_id: string;
  my_role: string;
  items: WorkspaceAgentStatus[];
}
