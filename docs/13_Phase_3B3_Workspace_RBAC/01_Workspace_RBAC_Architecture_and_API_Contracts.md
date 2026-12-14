# Phase 3B.3 Workspace RBAC Architecture and API Contracts

**Status:** Phase 3B.3A **Accepted & Closed** — Approved by Founder 14 December 2026 (`WD-01`–`WD-08`; `WR-B01`–`WR-B05` enforced in 3B.3B)  
**Database Revision:** `20261214_0006` (migration `20261214_0007` authorized for Phase 3B.3B)  
**Reviewed Head SHA:** `5e4ce6fb879c3586bb53a42a3392f292962dd183`  
**Date:** 14 December 2026

> **Trusted Identity Boundary (`WR-B03`):** Transaction-local PostgreSQL settings (`app.current_user_id`, `app.current_workspace_id`) are **not** inherently tamper-proof against a compromised database runtime credential or arbitrary SQL execution. They enforce tenant isolation on top of the trusted FastAPI application runtime boundary (which strictly derives actor identity from the verified JWT + active local session and never from request bodies, headers, path params, or query params).

---

## 1. Existing Role Model & Permission Matrix (No Role Rename — `WD-01`)

The database constraint `ck_memberships_role` (`20261211_0001` line 156) defines **four existing roles**: `owner`, `admin`, `analyst`, `viewer`. These are preserved as-is.

| Permission | `owner` | `admin` | `analyst` | `viewer` |
|---|---|---|---|---|
| View workspace details | ✓ | ✓ | ✓ | ✓ |
| Update workspace details (`name`, `timezone`, `locale`, `fy_start_month`) | ✓ | ✓ | — | — |
| List workspace members | ✓ | ✓ | ✓ | ✓ |
| Add existing verified user as `analyst` / `viewer` | ✓ | ✓ | — | — |
| Add / promote / demote / revoke `admin` | ✓ | — | — | — |
| Revoke `analyst` / `viewer` | ✓ | ✓ | — | — |
| Transfer ownership (`owner` → active non-owner member) | ✓ | — | — | — |
| Archive workspace *(customer-initiated, distinct from platform suspension)* | ✓ | — | — | — |
| View workspace audit events (`workspace_id` scoped) | ✓ | ✓ | — | — *(deferred API; see §6.10)* |
| Execute entitled CFO Agent *(subject to Phase 3B.4 & CFO design)* | ✓ | ✓ | ✓ | — |
| View completed CFO reports *(subject to Phase 3B.4 & CFO design)* | ✓ | ✓ | ✓ | ✓ |
| Manage subscriptions / billing | Future | — | — | — |

**Hard Prohibitions (Default-Deny):**
- No self-promotion, self-demotion via generic membership `PATCH`, or unauthorized role escalation.
- No `admin` creating, modifying, promoting, demoting, or revoking `owner` or `admin`.
- No generic membership `PATCH` or `DELETE` modifying or revoking an `owner` row (must use dedicated `transfer-ownership`; see §2.2).
- No workspace left without an **eligible owner** (see §2.3).
- No cross-workspace membership manipulation.
- No client-supplied `created_by_user_id`, `owner_user_id`, `status`, or `role` override on workspace creation.
- No access by `pending_verification`, `suspended`, or `deleted` users, or by `revoked` or `suspended` memberships.

---

## 2. Lifecycle Semantics: Archival, Ownership & Eligible Owners

### 2.1 Workspace Lifecycle: Archival vs Platform Suspension (`WR-A01`, `WD-02`)

Customer-initiated **archival** (`status = 'archived'`) and platform-imposed **suspension** (`status = 'suspended'`) are **distinct lifecycle states and operations**:

- `PATCH /api/v1/workspaces/{workspace_id}` **rejects** `status` in its request body (unknown/prohibited field → `422`). Customers cannot set `suspended`, `pending_deletion`, `deleted`, or `archived` through `PATCH`.
- **Archival** uses the dedicated endpoint `POST /api/v1/workspaces/{workspace_id}/archive` (active eligible `owner` only).
- **Platform suspension** (`active` ↔ `suspended`) and deletion (`pending_deletion`, `deleted`) are **out of scope for tenant APIs** and reserved for future platform-admin operations.

| From Status | To Status | Trigger | Allowed Caller | Post-Transition Behaviour |
|---|---|---|---|---|
| `active` | `archived` | `POST /api/v1/workspaces/{id}/archive` | Eligible `owner` | Sets `status='archived'`, `updated_at=now()`, emits `workspace.archived`. Workspace is immediately hidden from `GET /api/v1/workspaces` and all standard tenant endpoints (`is_active_workspace_member` / `is_active_workspace_owner` require `w.status = 'active'`, so subsequent requests return `404`). |
| `archived` | `archived` | Repeated `POST .../archive` | *(blocked)* | Rejected as `404` (workspace no longer active; avoids leaking existence of archived workspace to unauthorized callers). |
| `archived` | `active` | Restoration | **Deferred** | Out of MVP scope. Any future restore endpoint requires separate authorization and must re-verify eligible owner. |
| `active` | `suspended` | Platform admin | *(out of scope)* | Not exposed on tenant API. |
| `suspended` | `archived` | Tenant archive | *(blocked)* | Denied (`404` / DB `INVALID_WORKSPACE_STATUS`). Customer cannot bypass platform suspension by archiving. |

**Migration `0007` Downgrade Safety for `'archived'`:**
`downgrade()` MUST **first** check:
```sql
IF EXISTS (SELECT 1 FROM public.workspaces WHERE status = 'archived') THEN
    RAISE EXCEPTION 'Cannot downgrade 20261214_0007 while archived workspaces exist; manual review required';
END IF;
```
It must **never** silently convert `'archived'` rows to `'suspended'`, `'active'`, or `'deleted'`. Only if zero `'archived'` rows exist may `downgrade()` drop the functions and restore the original `ck_workspaces_status` constraint.

### 2.2 Ownership Transfer Semantics (`WR-A02`, `WD-06`)

Based on the existing approved architecture (`create_workspace_with_owner()` creates a single initial `owner` membership, and `workspace_memberships` allows only `owner`/`admin`/`analyst`/`viewer`):

- **MVP Ownership Model:** **Single active `owner` per workspace** (unless a future decision authorizes co-owners).
  - Generic `POST /members` **rejects** `role = 'owner'` (`422` at API, `22023` in DB).
  - Generic `PATCH /members/{member_id}` **rejects** `role = 'owner'` **and** rejects targeting any existing `owner` row (`403`/`409` at API, `42501`/`22023` in DB).
  - Generic `DELETE /members/{member_id}` **rejects** targeting any `owner` row (`403`/`409` at API, `42501`/`22023` in DB).
  - Therefore, ownership can **only** change via `POST /api/v1/workspaces/{workspace_id}/transfer-ownership`.
- **Eligible Target Member:** Must be a **different** user (`target_user_id <> actor_user_id`) who currently holds `workspace_memberships.status = 'active'` and `role IN ('admin', 'analyst', 'viewer')` in that workspace, **and** whose `public.users` row has `status = 'active'` and `email_verified = true`.
- **Outgoing Owner Resulting Role:** Atomically demoted from `'owner'` to **`'admin'`** (retains workspace access and audit visibility without leaving a dangling privilege escalation path; may later be revoked/demoted by the new owner).
- **Self-Transfer:** Rejected (`400`/`422` at API, `22023` `SELF_TRANSFER_NOT_ALLOWED` in DB).
- **Duplicate / Concurrent Requests:** Both execute under `SELECT ... FROM public.workspaces WHERE id = p_workspace_id FOR UPDATE`. The first succeeds atomically (updates outgoing owner → `admin`, updates target → `owner`, inserts `workspace.ownership.transferred` audit). The second re-reads the authoritative state under lock, sees the caller is no longer `owner` (now `admin`), and fails closed (`403` `OWNER_ROLE_REQUIRED`).
- **Atomicity:** Single DB transaction inside `transfer_workspace_ownership()`. If the audit insert fails (e.g., `53300`), the entire role swap rolls back atomically.

### 2.3 Eligible Owner Definition & Account Lifecycle (`WR-A07`)

Counting `workspace_memberships.role = 'owner' AND status = 'active'` alone is **insufficient** because the underlying `public.users` account could be `suspended`, `deleted`, or have `email_verified = false`.

- **Definition — Eligible Owner:** A row `(w, m, u)` such that:
  - `w.status = 'active'`
  - `m.workspace_id = w.id AND m.role = 'owner' AND m.status = 'active'`
  - `u.id = m.user_id AND u.status = 'active' AND u.email_verified = true`
  (This matches the exact predicate of `is_active_workspace_owner()` in `20261211_0002` lines 138–153.)
- **Interaction with Existing Identity Lifecycle (`20261211_0002` `upsert_identity_user`):**
  - `upsert_identity_user()` never reactivates `suspended` or `deleted` users (`SR-07`).
  - `workspaces.created_by_user_id` uses `ON DELETE RESTRICT`; `workspace_memberships.user_id` uses `ON DELETE CASCADE`. Hard-deleting a user row who is an `owner` would cascade-delete their `owner` membership and leave the workspace **orphaned** (zero owners).
- **MVP Safeguards:**
  - All ownership/membership mutations (`transfer_workspace_ownership`, `update_workspace_member_role`, `revoke_workspace_member`) verify **eligible owner** count (joining `public.users` with `status = 'active' AND email_verified = true`), not membership rows alone.
  - Because hard user deletion is **not** exposed in any MVP API (deletion/anonymization policy remains an open gate), workspaces cannot be orphaned by tenant self-service.
  - **Documented Residual Risk (`ORPHANED-WORKSPACE`):** If an operator manually suspends or deletes the sole `owner`'s user row at the DB/IdP level, the workspace remains inaccessible to non-owners for owner-only actions (`archive`, `transfer-ownership`, `admin` management). **Enterprise recovery infrastructure is deferred** pending Founder decision `WD-08` (see `02`). Safe MVP behaviour: fail closed (`404`/`403`), never auto-promote an `admin` or `analyst`.

---

## 3. Concurrency, Authorization & Lock Ordering (`WR-A03`)

### 3.1 Read Requests vs Privileged Mutations

- **Read requests** (`GET /workspaces`, `GET /workspaces/{id}`, `GET .../members`): Evaluate current committed state (`READ COMMITTED`) via `AuthenticatedContext` + `FORCE RLS` (`is_active_workspace_member`). Any membership revocation, workspace archival, or user suspension committed **before** the query begins denies the request (`404`). An in-flight read already past snapshot acquisition finishes cleanly without mutating state.
- **Privileged mutations** (all `POST`/`PATCH`/`DELETE` workspace and membership endpoints): **Never rely on pre-flight FastAPI checks alone.** Every mutation executes inside a single `SECURITY DEFINER` function that:
  1. Acquires row locks in a **strict, deadlock-free global order**:
     - **Step 1:** `public.workspaces` row (`FOR UPDATE`) — serializes **all** mutations on that workspace (update, archive, add/update/revoke member, transfer ownership).
     - **Step 2:** `public.users` row(s) (`FOR SHARE` for actor and target, ordered by `id ASC` to prevent deadlocks).
     - **Step 3:** `public.workspace_memberships` row(s) (`FOR UPDATE`, ordered by `id ASC`).
  2. **Revalidates authoritative state AFTER acquiring locks:**
     - `w.status = 'active'` (fails if concurrently archived or suspended).
     - Actor `u.status = 'active' AND u.email_verified = true` (fails if concurrently suspended/deleted).
     - Actor `m.status = 'active'` and authoritative `m.role` satisfies required permission (fails if concurrently demoted or revoked).
     - Target state (for member ops / transfer) is valid and meets eligibility rules.
  3. Performs the mutation and **mandatory same-transaction `public.audit_events` insert** inside the same function body.
- **Transaction Isolation Assumption:** PostgreSQL default `READ COMMITTED`. Under `READ COMMITTED`, after a blocked transaction acquires `FOR UPDATE` on `public.workspaces`, PostgreSQL re-reads the latest committed row version; re-querying `public.users` and `public.workspace_memberships` in subsequent statements sees the latest committed state of the blocking transaction.
- **Concurrent Races Covered:**
  - *Role demotion vs privileged mutation:* Serialized by workspace lock; demoted actor fails revalidation (`403`).
  - *Membership revocation vs privileged mutation:* Serialized by workspace lock; revoked actor fails revalidation (`404`).
  - *Workspace archival vs member add/update/transfer:* Serialized by workspace lock; post-archive mutation sees `w.status = 'archived'` and fails (`404`).
  - *Account suspension vs privileged mutation:* `FOR SHARE` on `public.users` row serializes against account-status `UPDATE`; suspended actor fails revalidation (`403`).
  - *Concurrent ownership transfer (2 requests):* Serialized by workspace lock; first commits swap, second sees caller is now `admin` and fails (`403`).

---

## 4. Workspace Audit Reuse & Compatibility (`WR-A04`)

### 4.1 Verified Existing `public.audit_events` Policies (`20261211_0002` lines 302–335)

- `audit_events_select` (`FOR SELECT TO agentcloud_app`): `USING (public.is_active_workspace_member(workspace_id))` — **Note:** currently allows **any active member** (including `analyst`/`viewer`), not just `owner`/`admin`.
- `audit_events_user_insert` (`FOR INSERT TO agentcloud_app`): requires `actor_type = 'user'`, `actor_user_id = current_setting('app.current_user_id')`, `workspace_id IS NOT NULL`, `is_active_workspace_member(workspace_id)`.
- `audit_events_definer_insert` (`FOR INSERT TO agentcloud_security_definer`): `WITH CHECK (true)`.
- `record_auth_audit_event(...)` (`20261214_0006`): strictly enforces the 9 auth event types with `workspace_id = NULL`. **Not modified in `0007`.**

### 4.2 Mandatory Mutation Audit vs Denied-Action Audit

| Scenario | Audit Event Type | Outcome | Persisted Where? | Policy Path | Failure Behaviour |
|---|---|---|---|---|---|
| Workspace created | `workspace.created` | `success` | Inside `create_workspace_with_owner()` | `audit_events_definer_insert` | **Fail-closed:** tx rolls back; no orphan workspace |
| Workspace updated | `workspace.updated` | `success` | Inside `update_workspace_details()` | `audit_events_definer_insert` | **Fail-closed:** tx rolls back |
| Workspace archived | `workspace.archived` | `success` | Inside `archive_workspace()` *(even though `w.status` is now `'archived'`)* | `audit_events_definer_insert` | **Fail-closed:** tx rolls back; workspace stays `'active'` |
| Member added / reactivated | `workspace.member.added` | `success` | Inside `add_workspace_member()` | `audit_events_definer_insert` | **Fail-closed:** tx rolls back |
| Member role changed | `workspace.member.role_changed` | `success` | Inside `update_workspace_member_role()` | `audit_events_definer_insert` | **Fail-closed:** tx rolls back |
| Member revoked | `workspace.member.revoked` | `success` | Inside `revoke_workspace_member()` *(works even if self-revoke or after revocation)* | `audit_events_definer_insert` | **Fail-closed:** tx rolls back |
| Ownership transferred | `workspace.ownership.transferred` | `success` | Inside `transfer_workspace_ownership()` *(actor is now `admin`, target is `owner`)* | `audit_events_definer_insert` | **Fail-closed:** tx rolls back; ownership unchanged |
| **Member** lacks role (e.g., `analyst` tries `PATCH /workspaces/{id}`) | `workspace.access.denied` | `denied` | API exception/denial handler after rolling back failed tx | Dedicated narrow `record_workspace_denial_audit()` (`SECURITY DEFINER`) **OR** `audit_events_user_insert` (caller is active member) | Best-effort/controlled: denial **always** returns `403` (never turns denial into success); emit sanitized error log if audit DB unavailable |
| **Non-member** attempts access (`404`) | `workspace.access.denied` | `denied` | **NOT written with target `workspace_id` by client/unprivileged insert** | Optional `workspace_id = NULL` security event via narrow `record_workspace_denial_audit()` *(only verified `actor_user_id`, bounded `reason_code`, `http_status=404`, no target workspace UUID leakage to target tenant's audit log)* | Always returns `404`; never weakens `audit_events_user_insert` or allows fabricated tenant audit events |

**Key Guarantee:** Direct SQL invocation of any lifecycle function by `agentcloud_app` **cannot** skip audit persistence — the `INSERT INTO public.audit_events` is unconditional inside the `SECURITY DEFINER` function body. There is **no** `emit_audit` toggle parameter.

### 4.3 Event Metadata Contracts & Prohibited Fields

All workspace audit events enforce `octet_length(metadata_sanitized::text) <= 1024`, exact allowed keys (no extra keys), non-null values, and `actor_type = 'user'`:

| `event_type` | `target_type` | Required `metadata_sanitized` Keys |
|---|---|---|
| `workspace.created` | `workspace` | `base_currency` *(existing `0002`)* |
| `workspace.updated` | `workspace` | `changed_fields` (array of allowed column names only, e.g. `["name","timezone"]`) |
| `workspace.archived` | `workspace` | `previous_status` (`"active"`), `new_status` (`"archived"`) |
| `workspace.member.added` | `workspace_membership` | `assigned_role`, `reactivated` (boolean) |
| `workspace.member.role_changed` | `workspace_membership` | `previous_role`, `new_role` |
| `workspace.member.revoked` | `workspace_membership` | `previous_role` |
| `workspace.ownership.transferred` | `workspace` | `previous_owner_member_id`, `new_owner_member_id`, `outgoing_role` (`"admin"`) |
| `workspace.access.denied` | `workspace` / `workspace_membership` / `NULL` | `reason_code` (allowlisted enum), `http_status` (`403` or `404`) |

**Prohibited in `metadata_sanitized`:** emails, full names, raw JWTs, provider subjects, passwords, session tokens, request bodies, stack traces, financial payloads, or free-form user strings.

---

## 5. Verified User Lookup & Privacy (`WR-A05`, `WD-04`)

- **Reconciled Input Contract:** `POST /api/v1/workspaces/{workspace_id}/members` accepts **`email` only** (matching `add_workspace_member(p_workspace_id, p_target_user_email, p_role)`). The earlier mention of "by email or ID" is removed.
- **Exact-Match Normalization:** `pg_catalog.lower(pg_catalog.btrim(p_target_user_email))` matched against the existing unique functional index `uq_users_email_lower` (`20261211_0001` line 63). No `LIKE`/`ILIKE`, no partial match, no global user-directory search endpoint.
- **Caller Restriction:** Only active eligible `owner` or `admin` of an active workspace may invoke `add_workspace_member()`.
- **Consistent Error Behaviour (Anti-Enumeration):** Whether the target email does not exist, is `pending_verification`, has `email_verified = false`, or is `suspended`/`deleted`, the function raises the same `22023` `TARGET_USER_NOT_ELIGIBLE` error and the API returns a uniform **`404`** `{"detail": "No eligible verified user found for the supplied email."}`.
  - *(Active duplicate membership returns `409` `MEMBER_ALREADY_EXISTS`; `suspended` membership row returns `409` `MEMBER_SUSPENDED` — **never** silently reactivated by `POST /members`!)*
- **Reactivation vs Suspended Membership:**
  - `status = 'revoked'` → may be reactivated (`status = 'active'`, `role = p_role`, `invited_by_user_id = v_actor_user_id`, `updated_at = now()`, `reactivated = true` in audit).
  - `status = 'suspended'` → **rejected** (`409` `MEMBER_SUSPENDED`). Requires separate explicit reinstatement (deferred).
- **Minimal Returned Identity:** Member responses return `id` (membership UUID), `user_id`, `role`, `status`, `display_name` (`full_name` or `NULL`), `joined_at` (`created_at`), `updated_at`. Raw `provider_subject`, `auth_provider`, `email_verified`, and other users' session/security metadata are **never** returned. `email` is returned only to `owner`/`admin` (masked or omitted for `analyst`/`viewer`? Implementation recommendation: return `email` to `owner`/`admin` only; omit for `analyst`/`viewer`).
- **Privacy & Unwanted-Membership Risk (`WD-07`):** Adding an existing verified user immediately activates their membership **without prior target-user consent** (no SMTP invitation/acceptance flow in MVP). This risk is explicitly flagged as pending Founder decision **`WD-07`** in `02` before 3B.3B implementation.

---

## 6. Minimal MVP API Contracts (`/api/v1/workspaces`) (`WR-A08`)

All endpoints require: `Authorization: Bearer <JWT>` + active local session + active verified user (`get_active_session_context()`). All request schemas set `extra="forbid"` (unknown or prohibited fields return `422`). All timestamps are ISO-8601 UTC. Standard error envelope: `{"detail": "<safe static message>", "code": "<STABLE_CODE>"}`.

### 6.1 Endpoint Summary

| Method & Path | Min Role | Purpose | Success | Audit Event |
|---|---|---|---|---|
| `POST /api/v1/workspaces` | Verified active user | Create workspace + atomic `owner` | `201` | `workspace.created` |
| `GET /api/v1/workspaces` | Verified active user | List caller's active workspaces | `200` | *(none)* |
| `GET /api/v1/workspaces/{workspace_id}` | `viewer` | Get workspace details | `200` | *(none)* |
| `PATCH /api/v1/workspaces/{workspace_id}` | `admin` | Update `name`, `timezone`, `locale`, `fy_start_month` *(no `status`!)* | `200` | `workspace.updated` |
| `POST /api/v1/workspaces/{workspace_id}/archive` | `owner` | Archive workspace (`active` → `archived`) | `200` | `workspace.archived` |
| `GET /api/v1/workspaces/{workspace_id}/members` | `viewer` | Paginated member list | `200` | *(none)* |
| `POST /api/v1/workspaces/{workspace_id}/members` | `admin` (`owner` for `admin`) | Add verified user by exact email (`analyst`/`viewer`/`admin` only) | `201` | `workspace.member.added` |
| `PATCH /api/v1/workspaces/{workspace_id}/members/{member_id}` | `admin` (`owner` for `admin`) | Update non-owner member role (`analyst`/`viewer`/`admin` only) | `200` | `workspace.member.role_changed` |
| `DELETE /api/v1/workspaces/{workspace_id}/members/{member_id}` | `admin` (`owner` for `admin`) | Soft-revoke non-owner member (`status='revoked'`) | `200` | `workspace.member.revoked` |
| `POST /api/v1/workspaces/{workspace_id}/transfer-ownership` | `owner` | Atomic ownership swap (`owner` → `admin`, target → `owner`) | `200` | `workspace.ownership.transferred` |
| `GET /api/v1/workspaces/{workspace_id}/audit-events` | `owner`, `admin` | **Deferred to Phase 3B.3B optional / 3B.4** (see §6.10) | — | — |

### 6.2 `POST /api/v1/workspaces`
- **Request:** `name` (str, trimmed, 1–120 chars), `slug` (str, lowercased, `^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$`), `country_code` (optional, default `"IN"`, 2 uppercase ASCII letters), `base_currency` (optional, default `"INR"`, 3 uppercase ASCII letters), `timezone` (optional, default `"Asia/Kolkata"`, 1–64 chars, validated IANA), `locale` (optional, default `"en-IN"`, 2–16 chars), `fy_start_month` (optional, int `1..12`, default `4`). `extra="forbid"` rejects `owner_user_id`, `created_by_user_id`, `role`, `status`.
- **Response (`201`):** `WorkspaceResponse` (`id`, `name`, `slug`, `country_code`, `base_currency`, `timezone`, `locale`, `fy_start_month`, `status`, `my_role="owner"`, `created_at`, `updated_at`).
- **Errors:** `401` unauth/revoked, `403` account disabled/unverified, `409` duplicate `slug`, `422` validation/unknown field, `503` audit/DB failure (rolled back).
- **Idempotency:** Not idempotent; duplicate `slug` returns `409`.
- **DB:** Calls `public.create_workspace_with_owner(...)` in one tx.

### 6.3 `GET /api/v1/workspaces`
- **Query Params:** `limit` (int `1..100`, default `50`), `cursor` (optional opaque cursor / offset `>=0`).
- **Ordering:** Deterministic `created_at ASC, id ASC`.
- **Response (`200`):** `{"items": [WorkspaceResponse, ...], "next_cursor": str | null}`. Only returns workspaces where `w.status='active'` and caller holds `m.status='active'`.

### 6.4 `GET /api/v1/workspaces/{workspace_id}`
- **Path:** `workspace_id` (UUID). Non-member / archived / suspended / unknown → `404`.
- **Response (`200`):** `WorkspaceResponse`.

### 6.5 `PATCH /api/v1/workspaces/{workspace_id}`
- **Request:** At least one of `name` (1–120), `timezone` (1–64, IANA), `locale` (2–16), `fy_start_month` (`1..12`). `extra="forbid"` rejects `status`, `slug`, `country_code`, `base_currency`, `created_by_user_id`, `owner_user_id`.
- **Response (`200`):** Updated `WorkspaceResponse`.
- **Errors:** `404` non-member/inactive, `403` `analyst`/`viewer`, `422` invalid/empty/unknown field, `503` audit/DB failure.
- **DB:** Calls `public.update_workspace_details(...)` (`FOR UPDATE` workspace lock + mandatory `workspace.updated` audit).

### 6.6 `POST /api/v1/workspaces/{workspace_id}/archive`
- **Request:** Empty body `{}` or optional `{"confirm": true}` (`extra="forbid"`).
- **Response (`200`):** `{"id": uuid, "status": "archived", "archived_at": iso8601}`.
- **Errors:** `404` non-member/already archived/suspended, `403` non-owner (`admin`/`analyst`/`viewer`), `503` audit/DB failure (rolled back, workspace stays `active`).
- **Idempotency:** Non-idempotent on second call — returns `404` once archived.
- **DB:** Calls `public.archive_workspace(p_workspace_id)` (`FOR UPDATE` workspace lock + mandatory `workspace.archived` audit).

### 6.7 `GET /api/v1/workspaces/{workspace_id}/members`
- **Query Params:** `limit` (int `1..100`, default `50`), `offset` (int `>=0`, default `0`), `include_revoked` (bool, default `false`; ignored/denied `403` for non-`owner`/`admin`).
- **Ordering:** Deterministic `created_at ASC, id ASC`.
- **Response (`200`):** `{"items": [MemberResponse, ...], "total": int}`. `email` included only when caller is `owner`/`admin`.

### 6.8 `POST /api/v1/workspaces/{workspace_id}/members`
- **Request:** `email` (str, trimmed/lowercased, max 320 chars, valid email syntax), `role` (`'admin' | 'analyst' | 'viewer'`). `role='owner'` rejected (`422`). `extra="forbid"`.
- **Response (`201`):** `MemberResponse`.
- **Errors:** `404` non-member workspace **or** target email missing/unverified/inactive (`TARGET_USER_NOT_ELIGIBLE`), `403` insufficient caller role (e.g., `admin` adding `admin`), `409` active duplicate (`MEMBER_ALREADY_EXISTS`) or suspended membership (`MEMBER_SUSPENDED`), `422` invalid input.
- **DB:** Calls `public.add_workspace_member(p_workspace_id, p_target_user_email, p_role)` (`FOR UPDATE` lock + mandatory `workspace.member.added` audit).

### 6.9 `PATCH /api/v1/workspaces/{workspace_id}/members/{member_id}` & `DELETE .../{member_id}`
- **`PATCH` Request:** `role` (`'admin' | 'analyst' | 'viewer'`). `role='owner'` rejected (`422`). `extra="forbid"`.
  - No-op same-role update returns `200` without duplicating audit or returns `200` unchanged (recommended: return `200`, no audit row if `previous_role = new_role`).
  - Targeting an `owner` row → `403`/`409` (`USE_TRANSFER_OWNERSHIP`).
  - Self-promotion → `403` (`SELF_ROLE_CHANGE_NOT_ALLOWED`).
  - `admin` modifying `admin` or setting `role='admin'` → `403`.
- **`DELETE` Request:** No body. Soft-revokes (`status='revoked'`).
  - Targeting an `owner` row → `403`/`409` (`USE_TRANSFER_OWNERSHIP`).
  - Already `revoked` → `200` idempotent (`{"id": member_id, "status": "revoked"}`) or `404` (recommended: `404` if not active to match least-info semantics, or `200` idempotent for `owner`/`admin`; finalize in 3B.3B).
  - `admin` revoking `admin` → `403`.
- **DB:** Call `update_workspace_member_role(...)` / `revoke_workspace_member(...)` under `FOR UPDATE` workspace lock + mandatory audit.

### 6.10 `POST /api/v1/workspaces/{workspace_id}/transfer-ownership` & Audit Viewing
- **Request:** `target_member_id` (UUID, required). `extra="forbid"`.
- **Response (`200`):** `{"workspace_id": uuid, "new_owner_member_id": uuid, "previous_owner_member_id": uuid, "previous_owner_role": "admin"}`.
- **Errors:** `404` non-member/inactive workspace or target member not found in workspace, `403` caller is not eligible `owner`, `409` target user not eligible (`status != 'active'` or `email_verified = false` or membership not `active`), `422` self-transfer (`target_member_id == caller_member_id`), `503` audit/DB failure (rolled back).
- **DB:** Calls `public.transfer_workspace_ownership(p_workspace_id, p_target_member_id)`.
- **Workspace Audit Viewing (`GET /api/v1/workspaces/{workspace_id}/audit-events`):** **Explicitly deferred** to a follow-up PR after 3B.3B core RBAC (note: `audit_events_select` currently allows any active member at PG16 level; when the endpoint is introduced, both API and RLS policy must be tightened to `owner`/`admin` only).

---

## 7. Narrow Migration Proposal (`20261214_0007` — Proposal Only, NOT Created or Executed)

### 7.1 `SECURITY DEFINER` Hardening Matrix (`WR-A06`)

Because `agentcloud_security_definer` has **`rolbypassrls = False`** and **6 tables enforce `FORCE RLS`**, every function below explicitly specifies:
- `OWNER TO agentcloud_security_definer`
- `SET search_path = pg_catalog, public, pg_temp`
- Fully qualified object names (`public.*`, `pg_catalog.*`)
- `REVOKE ALL FROM PUBLIC, agentcloud_auth_sync; GRANT EXECUTE TO agentcloud_app;`
- Actor derived **strictly** from `NULLIF(pg_catalog.current_setting('app.current_user_id', true), '')::uuid` (never from a parameter)
- Lock order: `public.workspaces FOR UPDATE` → `public.users FOR SHARE` (sorted by `id`) → `public.workspace_memberships FOR UPDATE` (sorted by `id`)
- Mandatory internal `INSERT INTO public.audit_events` (unconditional, no `emit_audit` flag)
- Explicit `22023` for invalid/null inputs, `42501` for insufficient role, `P0002` (mapped to `404`) for non-member/inactive workspace

| Function Signature | Internal AuthZ Check | Tables Touched (Privileges + RLS Needed) | Audit Event |
|---|---|---|---|
| `update_workspace_details(p_workspace_id uuid, p_name text, p_timezone text, p_locale text, p_fy_start_month smallint)` | Active user + active workspace + active `owner`/`admin` | `workspaces` (`SELECT, UPDATE`), `users` (`SELECT`), `workspace_memberships` (`SELECT`), `audit_events` (`INSERT`) | `workspace.updated` |
| `archive_workspace(p_workspace_id uuid)` | Active user + active workspace + active `owner` | `workspaces` (`SELECT, UPDATE`), `users` (`SELECT`), `workspace_memberships` (`SELECT`), `audit_events` (`INSERT`) | `workspace.archived` |
| `add_workspace_member(p_workspace_id uuid, p_target_user_email text, p_role text)` | Active user + active workspace + `owner` (for `admin`/`analyst`/`viewer`) or `admin` (for `analyst`/`viewer`); target `users.status='active' AND email_verified=true` | `workspaces` (`SELECT`), `users` (`SELECT`), `workspace_memberships` (`SELECT, INSERT, UPDATE`), `audit_events` (`INSERT`) | `workspace.member.added` |
| `update_workspace_member_role(p_workspace_id uuid, p_member_id uuid, p_new_role text)` | Active user + active workspace + role hierarchy; target not `owner`; no self-promotion | `workspaces` (`SELECT`), `users` (`SELECT`), `workspace_memberships` (`SELECT, UPDATE`), `audit_events` (`INSERT`) | `workspace.member.role_changed` |
| `revoke_workspace_member(p_workspace_id uuid, p_member_id uuid)` | Active user + active workspace + role hierarchy; target not `owner` | `workspaces` (`SELECT`), `users` (`SELECT`), `workspace_memberships` (`SELECT, UPDATE`), `audit_events` (`INSERT`) | `workspace.member.revoked` |
| `transfer_workspace_ownership(p_workspace_id uuid, p_target_member_id uuid)` | Active user + active workspace + eligible `owner`; target distinct active member + eligible user | `workspaces` (`SELECT`), `users` (`SELECT`), `workspace_memberships` (`SELECT, UPDATE`), `audit_events` (`INSERT`) | `workspace.ownership.transferred` |

*(Optional narrow helper if DB-persisted denial auditing is approved for `403`/`404`: `record_workspace_denial_audit(...)` with strict allowlisted `reason_code`, `http_status IN (403,404)`, `outcome='denied'`, zero PII, `workspace_id = NULL` for non-members.)*

### 7.2 Required Grant & RLS Policy Adjustments in Proposed `20261214_0007`

1. **Close unaudited direct workspace update bypass:** `REVOKE UPDATE (name, fy_start_month, timezone, locale, updated_at) ON public.workspaces FROM agentcloud_app;` and `DROP POLICY workspaces_owner_update ON public.workspaces;`.
2. **Add minimal definer `UPDATE` grants & scoped policies (zero `DELETE`/`TRUNCATE` grants):**
   - `GRANT UPDATE (name, timezone, locale, fy_start_month, status, updated_at) ON public.workspaces TO agentcloud_security_definer;`
     + `CREATE POLICY workspaces_definer_update ON public.workspaces FOR UPDATE TO agentcloud_security_definer USING (id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid) WITH CHECK (id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid);`
   - `GRANT UPDATE (role, status, invited_by_user_id, updated_at) ON public.workspace_memberships TO agentcloud_security_definer;`
     + `CREATE POLICY memberships_definer_update ON public.workspace_memberships FOR UPDATE TO agentcloud_security_definer USING (workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid) WITH CHECK (workspace_id = NULLIF(pg_catalog.current_setting('app.current_workspace_id', true), '')::uuid);`
   *(Note: each lifecycle function must call `PERFORM pg_catalog.set_config('app.current_workspace_id', p_workspace_id::text, true);` only **after** verifying `p_workspace_id IS NOT NULL` and matching any existing context, or assert `p_workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid`!)*
3. **Expand `ck_workspaces_status`** (if `WD-02` = Option B) to `status IN ('active', 'archived', 'suspended', 'pending_deletion', 'deleted')`.
4. **Update `verify_auth_database_compatibility()`** in Phase 3B.3B to assert `EXECUTE` on the new workspace functions and absence of direct `agentcloud_app` `UPDATE` on `public.workspaces`.
5. **Safe Downgrade:** Refuses if any row has `status = 'archived'`; otherwise drops the 6 functions, revokes definer `UPDATE` grants, restores `ck_workspaces_status`, and optionally restores `workspaces_owner_update`. Zero data rows deleted.
