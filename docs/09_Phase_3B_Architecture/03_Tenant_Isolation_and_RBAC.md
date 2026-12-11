# Tenant Isolation and Role-Based Access Control (RBAC)

**Status:** Proposed — Awaiting Founder Approval (`DR-04`)
**Date:** 11 December 2026

---

## 1. Core Security Principle: Default-Deny

Every protected API route enforces a strict, ordered server-side authorization pipeline. **Hiding UI elements in React is never a security control.**

```text
Incoming Request
  └─► 1. Authenticate Identity (valid JWT/session, user status == 'active')
        └─► 2. Resolve Workspace Context (path/header workspace_id)
              └─► 3. Verify Active Membership (workspace_memberships.status == 'active' AND workspace.status == 'active')
                    └─► 4. Enforce RBAC Permission (role in allowed roles for action)
                          └─► 5. Enforce Agent Entitlement (if agent route: active & within validity window)
                                └─► 6. Set Transaction-Local PG Context (SET LOCAL app.current_workspace_id)
                                      └─► Execute Workspace-Scoped Query & Emit Sanitized Audit Event
```

Any failure at steps 1–5 immediately aborts the request with `401` (unauthenticated) or `403` (forbidden/entitlement required) without touching tenant data. **Workspace membership, roles, and agent entitlements are never determined solely from JWT claims (`AC-03`);** they are always resolved from PostgreSQL on every request.

---

## 2. Role Model & Permission Matrix

Four workspace-scoped roles plus a strictly separated **Platform Administration** plane:

| Capability / Permission | Owner | Admin | Analyst | Viewer | Phase Scope |
|---|---|---|---|---|---|
| View company workspace & profile | ✓ | ✓ | ✓ | ✓ | **3B** |
| Edit company profile (name, FY, currency) | ✓ | ✓ | — | — | **3B** |
| View workspace members | ✓ | ✓ | — | — | **3B** |
| Manage members (invite, role change, revoke) | ✓ | ✓* | — | — | **3B / Deferred UI** |
| View agent catalogue & workspace entitlements | ✓ | ✓ | ✓ | ✓ | **3B** |
| Access entitled agent landing page (CFO Agent) | ✓ | ✓ | ✓ | ✓ | **3B** |
| Upload financial workbook | ✓ | ✓ | ✓ | — | *Future (3C)* |
| Generate financial analysis / Business Brief | ✓ | ✓ | ✓ | — | *Future (3D)* |
| View / download financial reports | ✓ | ✓ | ✓ | ✓ | *Future (3E)* |
| Transfer workspace ownership | ✓ | — | — | — | *Future / 3B+* |
| Request workspace deletion | ✓ | — | — | — | *Future / 3F* |
| **Grant / modify commercial agent entitlements** | **✗** | **✗** | **✗** | **✗** | **Platform Admin Only** |

*\*Admin cannot modify, suspend, or demote an `Owner`, and cannot assign the `Owner` role.*

---

## 3. Anti-Escalation & Isolation Invariants

1. **No Self-Granted Entitlements:** Customer workspace roles (`Owner`, `Admin`, `Analyst`, `Viewer`) have **zero** permission to create, extend, or reactivate `agent_entitlements`. Entitlement provisioning is restricted to the separate Platform Administration boundary (initially CLI/seed/admin-protected internal mechanism for pilot provisioning).
2. **No Role Self-Escalation:** A user cannot change their own role. An `Admin` cannot promote anyone to `Owner` or modify an existing `Owner`.
3. **Single-Owner Continuity:** A workspace cannot be left with zero active `Owner` memberships; attempts to demote or revoke the sole `Owner` are rejected (`409 Conflict`).
4. **One Company per Workspace (`AC-05`):** Each `workspaces` row represents exactly one legal/operating company (`country_code = 'IN'`, `base_currency = 'INR'`, `timezone = 'Asia/Kolkata'`, `locale = 'en-IN'`, `fy_start_month = 4` as initial Indian MVP defaults, not hardcoded platform-wide restrictions). No shared cross-company queries or joins are permitted.
5. **Cross-Tenant Non-Disclosure:** If an authenticated user requests a `workspace_id` they are not an active member of, return `403 Forbidden` (or `404` consistently if resource-existence leakage is a concern; never return another tenant's metadata or distinguish "exists for another tenant" vs "no access").
6. **MVP Simplification Option:** For initial Phase 3B MVP, workspace creation provisions the authenticated creator as `Owner` transactionally. Member invitation UI (`Admin`/`Analyst`/`Viewer` invites) can be deferred to a follow-up increment while keeping the full `workspace_memberships` schema and backend RBAC enforcement in place.
