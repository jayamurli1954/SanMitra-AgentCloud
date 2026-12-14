# Phase 3B.3 Workspace RBAC Security Test Plan and Decision Register

**Status:** Phase 3B.3A Design Proposal (Docs-Only — Pending Founder Decisions & Approval for 3B.3B)  
**Date:** 14 December 2026  

---

## 1. Founder Decisions Required Before Phase 3B.3B

| ID | Decision | Options | Recommendation |
|---|---|---|---|
| **WD-01** | Keep existing 4-role enum (`owner`, `admin`, `analyst`, `viewer`) | **A:** Preserve as-is / **B:** Rename `analyst`+`viewer` to `member` | **Option A** — zero constraint change, matches CFO Agent read/analysis workflows |
| **WD-02** | Workspace archival status value | **A:** Reuse `status='suspended'` / **B:** Add `'archived'` to `ck_workspaces_status` in `0007` | **Option B** (clear semantic distinction between admin-archived vs platform-suspended) |
| **WD-03** | Authorize narrow migration `20261214_0007_workspace_rbac_functions.py` | **A:** Approve 6 `SECURITY DEFINER` lifecycle fns (zero broad grants) / **B:** Grant direct table writes | **Option A** — matches Phase 3B.2 least-privilege pattern & enables atomic last-owner locking |
| **WD-04** | MVP member addition without SMTP | **A:** Add existing verified users by email (no email sent) / **B:** Wait for SMTP | **Option A** — keeps MVP unblocked at ₹0 spend; SMTP stays gated |
| **WD-05** | Unauthorized workspace HTTP status | **A:** `404` for non-members (hides existence) + `403` for members lacking role / **B:** Always `403` | **Option A** — prevents workspace UUID enumeration |
| **WD-06** | Separate `POST .../transfer-ownership` endpoint vs `PATCH` | **A:** Explicit `POST /api/v1/workspaces/{id}/transfer-ownership` / **B:** Implicit via `PATCH` | **Option A** — safer, unmistakable audit trail (`workspace.ownership.transferred`) |

---

## 2. Mandatory Phase 3B.3C Security Acceptance Test Matrix (Real PG16)

1. Unauthenticated (`401`), revoked session (`401`), and disabled/suspended account (`403`) rejection.
2. Atomic workspace + initial `owner` creation via `create_workspace_with_owner()`; duplicate slug (`409`); no orphan workspace on audit failure (rollback verified).
3. Client-supplied `owner_user_id` / `created_by_user_id` / `role` overrides ignored/rejected.
4. Full permission matrix verification for `owner`, `admin`, `analyst`, and `viewer` across all endpoints.
5. Self-promotion & `admin` creating/modifying `admin`/`owner` rejected (`403`).
6. Last-owner demotion/revocation rejected — **including concurrent 2-thread barrier test** under `FOR UPDATE` workspace lock.
7. Duplicate active membership rejected (`409`); revoking membership terminates access immediately on next request; re-adding `revoked` member succeeds cleanly for authorized caller.
8. Cross-tenant isolation: User A cannot read, update, archive, list members, add/modify/revoke members, or view audit events of Workspace B (`404` + PG RLS returns `0` rows).
9. Connection-pool reuse cleanup: `app.current_user_id` and `app.current_workspace_id` both `NULL` on same `id(dbapi_connection)` after commit, rollback, and exception.
10. Workspace audit integrity: append-only (`UPDATE`/`DELETE`/`TRUNCATE` denied), `workspace_id` populated, denied actions audited without turning denial into success.
11. Wrong runtime role (`migrator` / `auth_sync`) rejected by compatibility gate and function privileges (`PUBLIC=False`).
12. All existing **106** backend tests and **21** Phase 2 regression tests remain green.

---

## 3. Preserved Gates

Phase 3B.3 does **not** close live Supabase Auth/hook/freshness, `IS-03`–`IS-05`, `SR-07` across future business routes, SMTP, production secrets/deployment/rollback, deletion/anonymisation policy, agent entitlements (**Phase 3B.4**), or `C-01`–`C-06` CFO ingestion gates.
