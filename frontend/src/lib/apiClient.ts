/**
 * Typed fetch API client with no-store caching, AbortController support, and memory-only Bearer token (FE-04/FE-05).
 */

import type {
  BusinessBriefResponse,
  CfoIntelligence,
  FinancialUploadListResponse,
  FinancialUploadSummary,
  OnboardingStatus,
  SessionInfo,
  WorkspaceAgentStatus,
  WorkspaceMember,
} from "../types";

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

async function requestJson<T>(
  path: string,
  options: {
    method?: string;
    token: string;
    body?: BodyInit;
    headers?: Record<string, string>;
    signal?: AbortSignal;
  },
): Promise<{ status: number; data: T }> {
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
  return { status: response.status, data: parsed as T };
}

export async function createOrVerifySession(token: string, signal?: AbortSignal): Promise<SessionInfo> {
  const res = await requestJson<SessionInfo>("/api/v1/auth/session", {
    method: "POST",
    token,
    signal,
  });
  return res.data;
}

export async function logoutSession(token: string): Promise<void> {
  try {
    await requestJson<unknown>("/api/v1/auth/logout", { method: "POST", token });
  } catch {
    // Clear local state regardless of network failure.
  }
}

export async function fetchOnboardingStatus(token: string, signal?: AbortSignal): Promise<OnboardingStatus> {
  const res = await requestJson<OnboardingStatus>("/api/v1/onboarding/status", { token, signal });
  return res.data;
}

export async function createOnboardingWorkspace(
  token: string,
  name: string,
  slug: string,
): Promise<{ workspace_id: string }> {
  const res = await requestJson<{ workspace: { id: string } }>("/api/v1/onboarding/workspace", {
    method: "POST",
    token,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, slug }),
  });
  return { workspace_id: res.data.workspace.id };
}

export async function fetchUploads(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<FinancialUploadListResponse> {
  const res = await requestJson<FinancialUploadListResponse>(
    `/api/v1/workspaces/${workspaceId}/financial-ingestion/uploads?limit=100`,
    { token, signal },
  );
  return res.data;
}

export async function downloadTemplateBlob(
  token: string,
  workspaceId: string,
): Promise<Blob> {
  const response = await fetch(`/api/v1/workspaces/${workspaceId}/financial-ingestion/template`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new ApiError(response.status, `Template download failed (HTTP ${response.status})`);
  }
  return response.blob();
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
      "X-Filename": file.name,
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
  if (response.status === 200 || response.status === 201 || (response.status === 422 && parsed && typeof parsed === "object" && "upload_id" in parsed)) {
    return { status: response.status, summary: parsed as FinancialUploadSummary };
  }
  const detail =
    parsed && typeof parsed === "object" && "detail" in parsed && typeof (parsed as { detail: unknown }).detail === "string"
      ? (parsed as { detail: string }).detail
      : `Upload failed (HTTP ${response.status})`;
  throw new ApiError(response.status, detail, parsed);
}

export async function fetchCfoIntelligence(
  token: string,
  workspaceId: string,
  uploadId: string,
  signal?: AbortSignal,
): Promise<CfoIntelligence> {
  const res = await requestJson<CfoIntelligence>(
    `/api/v1/workspaces/${workspaceId}/cfo/uploads/${uploadId}/intelligence`,
    { token, signal },
  );
  return res.data;
}

export async function fetchBusinessBrief(
  token: string,
  workspaceId: string,
  uploadId: string,
  signal?: AbortSignal,
): Promise<BusinessBriefResponse> {
  const res = await requestJson<BusinessBriefResponse>(
    `/api/v1/workspaces/${workspaceId}/cfo/uploads/${uploadId}/business-brief`,
    { token, signal },
  );
  return res.data;
}

export async function fetchWorkspaceMembers(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<WorkspaceMember[]> {
  const res = await requestJson<{ members: WorkspaceMember[] }>(
    `/api/v1/workspaces/${workspaceId}/members?limit=100`,
    { token, signal },
  );
  return res.data.members;
}

export async function fetchWorkspaceAgents(
  token: string,
  workspaceId: string,
  signal?: AbortSignal,
): Promise<WorkspaceAgentStatus[]> {
  const res = await requestJson<{ agents: WorkspaceAgentStatus[] }>(
    `/api/v1/workspaces/${workspaceId}/agents`,
    { token, signal },
  );
  return res.data.agents;
}
