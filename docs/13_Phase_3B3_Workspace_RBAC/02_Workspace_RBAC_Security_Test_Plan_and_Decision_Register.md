# Phase 3B.3 Workspace RBAC Security Test Plan and Decision Register

**Status:** Phase 3B.3A Design Proposal — **Revised Post Independent Review** (Docs-Only — Pending Re-Review & Explicit Founder Approval)  
**Reviewed Prior Head SHA:** `04193dcd0976a073e15ed60a0d8dd08f6de248c6`  
**Date:** 14 December 2026

---

## 1. Founder Decision Register (Distinguishing Recommended vs Approved)

> **Important:** Independent architecture review recommended `WD-01`–`WD-06` in principle, subject to the safeguards documented in `01`. **None of the decisions below are explicitly Founder-approved yet.** Phase 3B.3B implementation and migration `20261214_0007` remain **unauthorized**.

| ID | Decision | Options | Recommendation | Status |
|---|---|---|---|---|
| **WD-01** | Keep existing 4-role enum (`owner`, `admin`, `analyst`, `viewer`) | **A:** Preserve as-is / **B:** Rename `analyst`+`viewer` to `member` | **Option A** — zero constraint change, matches CFO Agent read/analysis workflows | **Recommended — Pending Founder Approval** |
| **WD-02** | Workspace archival status value & restoration | **A:** Reuse `status='suspended'` / **B:** Add `'archived'` to `ck_workspaces_status` in `0007` with dedicated `POST .../archive` (restore deferred) | **Option B** — distinct from platform suspension; safe downgrade blocks if `'archived'` rows exist | **Recommended — Pending Founder Approval** |
| **WD-03** | Authorize narrow migration `20261214_0007_workspace_rbac_functions.py` | **A:** Approve 6 `SECURITY DEFINER` lifecycle fns + scoped definer `UPDATE` grants/policies + revoke direct `agentcloud_app` workspace `UPDATE` / **B:** Grant direct table writes | **Option A** — least-privilege, closes unaudited direct update bypass, enforces `FORCE RLS` + atomic locking | **Recommended — Pending Founder Approval** |
| **WD-04** | MVP member addition without SMTP | **A:** Exact-match normalized email lookup for existing verified active users / **B:** Wait for SMTP | **Option A** — keeps MVP unblocked at ₹0 spend; SMTP stays gated | **Recommended — Pending Founder Approval** |
| **WD-05** | Unauthorized workspace HTTP status | **A:** `404` for non-members & inactive workspaces + `403` for active members lacking role / **B:** Always `403` | **Option A** — prevents workspace UUID enumeration | **Recommended — Pending Founder Approval** |
| **WD-06** | Dedicated ownership transfer endpoint (single-owner MVP) | **A:** Explicit `POST /api/v1/workspaces/{id}/transfer-ownership` (outgoing owner → `admin`; blocked on generic `PATCH`/`DELETE`) / **B:** Implicit via `PATCH` | **Option A** — unmistakable atomic audit trail; blocks bypasses | **Recommended — Pending Founder Approval** |
| **WD-07** *(new — `WR-A05`)* | Immediate membership activation without target-user consent (no SMTP) | **A:** Accept immediate activation for MVP with clear UI/audit disclosure / **B:** Add pending in-app invitation acceptance state before activation | **Option A** (for private pilot/MVP only) or **Option B** (before open public signup) | **Open — Needs Founder Decision** |
| **WD-08** *(new — `WR-A07`)* | Recovery policy for orphaned workspaces (sole owner suspended/deleted) | **A:** Defer enterprise recovery tooling; fail closed (`404`/`403`) in MVP / **B:** Design platform-admin ownership recovery tool | **Option A** — no enterprise recovery infrastructure without separate approval | **Open — Needs Founder Decision** |

---

## 2. Mandatory Phase 3B.3C Security Acceptance Test Matrix

**Test Type Legend:** `Unit` = pure Python/schema validation (no DB), `PG16` = real PostgreSQL 16 integration test against `agentcloud_test` (including direct SQL calls as `agentcloud_app`), `API` = FastAPI request-level test against real `agentcloud_test` via `agentcloud_app`.

| # | Acceptance Scenario | Review Ref | Test Type | Required Assertion |
|---|---|---|---|---|
| 1 | Unauthenticated (`401`), revoked session (`401`), disabled/suspended/unverified user (`403`) rejection across all `/api/v1/workspaces` endpoints | Baseline | `API` | All endpoints reject before mutation; zero audit/state changes. |
| 2 | Atomic workspace + initial `owner` creation via `create_workspace_with_owner()`; duplicate slug (`409`); no orphan workspace on audit insert failure (`SQLSTATE 53300` trigger) | `WR-A04` | `PG16` + `API` | Full rollback; zero orphaned `workspaces` or `workspace_memberships` rows. |
| 3 | Request schema hardening: client-supplied `owner_user_id`, `created_by_user_id`, `status` (on create/`PATCH`), `role='owner'` (on `POST`/`PATCH` members), unknown fields | `WR-A01`, `WR-A08` | `Unit` + `API` | Rejected with `422` (`extra="forbid"`). |
| 4 | Full permission matrix for `owner`, `admin`, `analyst`, and `viewer` across all 10 active endpoints | Baseline | `API` | Exact allow/`403` match with `01` §1. |
| 5 | Self-promotion, self-role-change, `admin` adding/modifying/revoking `admin` or `owner`, generic `PATCH`/`DELETE` targeting an `owner` | `WR-A02` | `PG16` + `API` | Rejected (`403`/`42501` or `422`/`22023`); zero state change. |
| 6 | **Workspace archival (`WR-A01`):** `owner` archives `active` → `archived`; non-owner gets `403`; post-archive `GET`/`PATCH`/`POST` return `404`; archived workspace hidden from `GET /workspaces`; repeat archive returns `404`; suspended workspace cannot be archived; `PATCH` with `status='suspended'` returns `422`; `alembic downgrade` refuses when an `'archived'` row exists | `WR-A01` | `PG16` + `API` | State transitions exact; downgrade raises exception without mutating rows. |
| 7 | **Ownership transfer (`WR-A02`):** Eligible target promoted to `owner`, outgoing owner atomically demoted to `admin`; self-transfer rejected (`422`/`22023`); ineligible target (revoked/suspended membership or suspended/unverified user) rejected (`409`/`22023`); **2-thread concurrent transfer barrier test** under `FOR UPDATE` lock | `WR-A02`, `WR-A03`, `WR-A07` | `PG16` + `API` | Exactly 1 winner, 1 `403`; outgoing owner becomes `admin`; audit row present once. |
| 8 | **Eligible owner & account lifecycle (`WR-A07`):** Sole owner user marked `suspended` (test fixture) → workspace owner-only actions fail closed (`403`/`404`); non-owner cannot self-promote or bypass; `owner` transfer to suspended user rejected | `WR-A07` | `PG16` + `API` | Zero orphaned elevation; fails closed safely. |
| 9 | **Authorization concurrency & lock ordering (`WR-A03`):** Deterministic 2-thread barrier tests for: (a) concurrent role demotion vs `update_workspace_details`/`add_member`, (b) concurrent membership revocation vs `PATCH`, (c) concurrent `archive_workspace` vs `add_member`/`transfer_ownership`, (d) concurrent user suspension (`FOR SHARE` on `users`) vs privileged mutation | `WR-A03` | `PG16` | Blocked tx revalidates after lock and fails closed with zero partial mutation. |
| 10 | **Verified user lookup & privacy (`WR-A05`):** Case/whitespace-normalized exact email match; missing/unverified/suspended/deleted emails return identical `404` (`TARGET_USER_NOT_ELIGIBLE`); active duplicate returns `409`; `revoked` member reactivates (`reactivated=true` audit); `suspended` membership returns `409` (not reactivated); no sensitive fields in response; `analyst`/`viewer` cannot view raw email if restricted | `WR-A05` | `PG16` + `API` | Zero directory enumeration; exact status/audit distinction. |
| 11 | **Direct `SECURITY DEFINER` invocation & privilege check (`WR-A06`):** As `agentcloud_app` directly in SQL: (a) direct `UPDATE public.workspaces` denied (grant revoked); (b) direct `INSERT`/`UPDATE`/`DELETE` on `workspace_memberships` denied; (c) calling lifecycle functions without `app.current_user_id` or for another workspace fails; (d) `agentcloud_security_definer` verified `rolbypassrls=False`; (e) `PUBLIC` & `agentcloud_auth_sync` hold zero `EXECUTE` on all 6 lifecycle functions; (f) `search_path` pinned to `pg_catalog, public, pg_temp` | `WR-A06` | `PG16` | Least-privilege and `FORCE RLS` enforced at DB boundary independent of FastAPI. |
| 12 | **Audit compatibility & failure rollback (`WR-A04`):** Mandatory audit row persisted inside same tx for all 6 mutations **including when invoked directly in SQL**; `BEFORE INSERT` trigger raising `SQLSTATE 53300` on `public.audit_events` rolls back `create`, `update`, `archive`, `add_member`, `role_change`, `revoke`, and `transfer_ownership` atomically; `archive` and `revoke` and `transfer_ownership` persist audit cleanly even when actor loses access/owner role; non-member `404` cannot write fabricated rows into target workspace audit log; append-only (`UPDATE`/`DELETE`/`TRUNCATE` denied) | `WR-A04` | `PG16` + `API` | Zero unaudited successful mutations; zero rollback leaks; denial never becomes success. |
| 13 | Cross-tenant isolation: User A cannot read, update, archive, list members, add/modify/revoke members, or transfer ownership on Workspace B (`404` + PG RLS returns `0` rows) | Baseline | `PG16` + `API` | Zero cross-tenant leakage. |
| 14 | Connection-pool reuse cleanup: `app.current_user_id` and `app.current_workspace_id` both `NULL` on same `id(dbapi_connection)` after commit, rollback, and exception | Baseline | `PG16` | Zero context leakage across pooled connections. |
| 15 | Pagination, deterministic ordering (`created_at ASC, id ASC`), `limit` bounds (`1..100`), error response contract | `WR-A08` | `API` | Deterministic, bounded responses. |
| 16 | Wrong runtime role (`migrator` / `auth_sync`) rejected by compatibility gate and function privileges (`PUBLIC=False`) | Baseline | `PG16` | Gate refuses wrong roles. |
| 17 | All existing **106** backend tests and **21** Phase 2 regression tests remain green | Baseline | `PG16` + `Unit` | `127/127` passing with zero regressions. |

---

## 3. Preserved Gates

Phase 3B.3 does **not** close live Supabase Auth/hook/freshness, `IS-03`–`IS-05`, `SR-07` across future business routes, SMTP, production secrets/deployment/rollback, deletion/anonymisation policy, agent entitlements (**Phase 3B.4**), or `C-01`–`C-06` CFO ingestion gates.
