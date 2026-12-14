/**
 * Memory-only application state reducer with request-generation guard (FE-04, FE-05, FE-R02).
 * Stale responses from prior sessions, workspaces, or snapshots are unconditionally discarded.
 */

import type {
  BusinessBriefResponse,
  CfoIntelligence,
  FinancialUploadSummary,
  OnboardingStatus,
  SessionInfo,
  WorkspaceAgentStatus,
  WorkspaceMember,
} from "../types";

export interface AppState {
  token: string | null;
  session: SessionInfo | null;
  onboarding: OnboardingStatus | null;
  activeWorkspaceId: string | null;
  activeUploadId: string | null;
  generation: number;
  uploads: FinancialUploadSummary[];
  intelligence: CfoIntelligence | null;
  brief: BusinessBriefResponse | null;
  members: WorkspaceMember[];
  agents: WorkspaceAgentStatus[];
  loading: boolean;
  error: string | null;
}

export const INITIAL_STATE: AppState = {
  token: null,
  session: null,
  onboarding: null,
  activeWorkspaceId: null,
  activeUploadId: null,
  generation: 0,
  uploads: [],
  intelligence: null,
  brief: null,
  members: [],
  agents: [],
  loading: false,
  error: null,
};

export type AppAction =
  | { type: "CLEAR_ALL"; error?: string | null }
  | { type: "SET_AUTH"; token: string; session: SessionInfo; onboarding: OnboardingStatus }
  | { type: "SELECT_WORKSPACE"; workspaceId: string | null }
  | { type: "SELECT_UPLOAD"; uploadId: string | null }
  | { type: "SET_LOADING"; loading: boolean }
  | { type: "SET_ERROR"; error: string | null }
  | {
      type: "APPLY_WORKSPACE_DATA";
      generation: number;
      workspaceId: string;
      uploads: FinancialUploadSummary[];
      members: WorkspaceMember[];
      agents: WorkspaceAgentStatus[];
    }
  | {
      type: "APPLY_REPORT_DATA";
      generation: number;
      workspaceId: string;
      uploadId: string;
      intelligence: CfoIntelligence;
      brief: BusinessBriefResponse;
    };

export function appReducer(state: AppState, action: AppAction): AppState {
  switch (action.type) {
    case "CLEAR_ALL":
      return {
        ...INITIAL_STATE,
        generation: state.generation + 1,
        error: action.error ?? null,
      };
    case "SET_AUTH": {
      const firstWs = action.onboarding.workspaces[0]?.workspace_id ?? null;
      return {
        ...INITIAL_STATE,
        token: action.token,
        session: action.session,
        onboarding: action.onboarding,
        activeWorkspaceId: firstWs,
        generation: state.generation + 1,
      };
    }
    case "SELECT_WORKSPACE":
      return {
        ...state,
        activeWorkspaceId: action.workspaceId,
        activeUploadId: null,
        uploads: [],
        intelligence: null,
        brief: null,
        members: [],
        agents: [],
        error: null,
        generation: state.generation + 1,
      };
    case "SELECT_UPLOAD":
      return {
        ...state,
        activeUploadId: action.uploadId,
        intelligence: null,
        brief: null,
        error: null,
        generation: state.generation + 1,
      };
    case "SET_LOADING":
      return { ...state, loading: action.loading };
    case "SET_ERROR":
      return { ...state, error: action.error, loading: false };
    case "APPLY_WORKSPACE_DATA": {
      // FE-R02: Reject stale responses unconditionally even if AbortController failed.
      if (action.generation !== state.generation || action.workspaceId !== state.activeWorkspaceId) {
        return state;
      }
      const eligible = action.uploads.find((u) => u.status === "accepted" && u.report_eligible);
      return {
        ...state,
        uploads: action.uploads,
        members: action.members,
        agents: action.agents,
        activeUploadId: state.activeUploadId ?? eligible?.upload_id ?? null,
        loading: false,
      };
    }
    case "APPLY_REPORT_DATA": {
      if (
        action.generation !== state.generation ||
        action.workspaceId !== state.activeWorkspaceId ||
        action.uploadId !== state.activeUploadId
      ) {
        return state;
      }
      return {
        ...state,
        intelligence: action.intelligence,
        brief: action.brief,
        loading: false,
      };
    }
  }
}
