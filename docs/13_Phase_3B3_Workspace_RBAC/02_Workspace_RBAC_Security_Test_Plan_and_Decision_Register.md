# Phase 3B.3 Workspace RBAC Security Test Plan and Decision Register

**Status:** Phase 3B.3A **Accepted & Closed** — Founder Decisions `WD-01`–`WD-08` **Approved** (`WR-B01`–`WR-B05` mandatory for Phase 3B.3B)  
**Reviewed Head SHA:** `5e4ce6fb879c3586bb53a42a3392f292962dd183`  
**Date:** 14 December 2026

---

## 1. Founder Decision Register (Explicitly Approved — 14 December 2026)

| ID | Decision | Approved Option | Key Safeguards / Conditions | Status |
|---|---|---|---|---|
| **WD-01** | Keep existing 4-role enum (`owner`, `admin`, `analyst`, `viewer`) | **Option A** — Preserve as-is | Matches CFO Agent read/analysis workflows; zero role migration | **Approved** |
| **WD-02** | Workspace archival status value & restoration | **Option B** — Add `'archived'` to `ck_workspaces_status` | Dedicated `POST .../archive` with `confirm=true`; restore deferred; downgrade refuses when `'archived'` rows exist | **Approved** |
| **WD-03** | Authorize narrow migration `20261214_0007_workspace_rbac_functions.py` | **Option A** — Narrow `SECURITY DEFINER` lifecycle fns | Least-privilege grants; revoke direct `agentcloud_app` `UPDATE` on `workspaces`; enforce `FORCE RLS` + atomic locking | **Approved** |
| **WD-04** | MVP member addition without SMTP | **Option A** — Exact-match normalized email lookup | Existing verified active users only; anti-enumeration `404`; no directory search | **Approved** |
| **WD-05** | Unauthorized workspace HTTP status | **Option A** — `404` non-member/inactive, `403` insufficient role | Prevents workspace UUID enumeration | **Approved** |
| **WD-06** | Dedicated ownership transfer endpoint (single-owner MVP) | **Option A** — `POST .../transfer-ownership` | Outgoing owner → `admin`; self-transfer `422`; generic `PATCH`/`DELETE` of owner `403` | **Approved** |
| **WD-07** | Immediate membership activation without target-user consent | **Option A** — Controlled MVP/customer pilot only | Owner obtains consent out-of-band; in-app membership acceptance **mandatory before open public signup** | **Approved** |
| **WD-08** | Recovery policy for orphaned workspaces | **Option A** — Defer enterprise recovery tooling | Fail closed (`404`/`403`); no automatic promotion; recovery only via separately authorized & audited support procedure | **Approved** |

### Additional Mandatory Phase 3B.3B Implementation Gates (`WR-B01`–`WR-B05`)

- **WR-B01 — Audit authenticity:** Prevent direct `agentcloud_app` insertion of fabricated workspace mutation success events (`REVOKE INSERT` on `public.audit_events` or tightly enforce non-spoofable policy); all 7 workspace mutations persist audit atomically inside `SECURITY DEFINER` functions; preserve auth audit contracts.
- **WR-B02 — Audit visibility:** Restrict `audit_events_select` RLS at the PG16 boundary to active eligible `owner` / `admin` only (do not defer DB enforcement even though the audit-viewing API is deferred).
- **WR-B03 — Trusted identity boundary:** Document that `app.current_user_id` / `app.current_workspace_id` depend on the trusted application runtime boundary; verify HTTP requests cannot override actor identity; test missing/malformed/mismatched context; do not claim protection against compromised DB runtime credentials.
- **WR-B04 — Lock privileges & migration safety:** Verify exact PG16 privileges required for `FOR UPDATE` / `FOR SHARE`; deterministic locking + post-lock revalidation; test `upgrade` → `downgrade` → `upgrade` on `agentcloud_test`; downgrade restores exact prior grants, policies, and function definitions and refuses when `'archived'` rows exist.
- **WR-B05 — Final API contract defaults:** Self-transfer `422`; generic `PATCH`/`DELETE` on `owner` `403`; repeated authorized revocation `200` (no duplicate audit); same-role update `200` (no duplicate audit); member `email` visible to `owner`/`admin` only; unauthorized `include_revoked` `403`; archival requires explicit `confirm=true`; enforce/fail-closed on single active owner invariant; verify rollback & pooled connection cleanup on cancellation.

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
