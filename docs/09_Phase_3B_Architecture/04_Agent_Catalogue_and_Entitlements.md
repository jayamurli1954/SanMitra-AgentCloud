# Agent Catalogue and Subscription Entitlements

**Status:** Proposed — Awaiting Founder Approval (`DR-05`)
**Date:** 11 December 2026

---

## 1. Purpose

Decouple platform identity/workspaces from individual AI agent products so SanMitra AgentCloud can host multiple independently subscribable agents over time while enabling **only the CFO Agent** in Phase 3B.

---

## 2. Agent Catalogue (`agent_catalogue`)

| `agent_key` | `display_name` | Initial `status` | Purpose |
|---|---|---|---|
| `cfo_agent` | **CFO Agent** | `active` | Deterministic financial intelligence & Business Brief (enabled in 3B/3C/3D) |
| `legal_research_agent` | Legal Research Agent | `coming_soon` | Illustrative future catalogue entry (optional seed, non-entitleable) |
| `compliance_agent` | Compliance Agent | `coming_soon` | Illustrative future catalogue entry (optional seed, non-entitleable) |

- Only `status = 'active'` agents can be granted active entitlements or launched.
- Future agents are **not** implemented in Phase 3B.

---

## 3. Entitlement Lifecycle & Enforcement (`agent_entitlements`)

### 3.1 State Machine

| State | Allowed Access? | Condition / Trigger |
|---|---|---|
| `active` | **Yes** (if `now()` ∈ `[valid_from, valid_until)` or `valid_until IS NULL`) | Explicitly granted by Platform Admin / pilot provisioning (`grant_source = 'pilot_manual' | 'dev_seed' | 'future_billing'`) |
| `expired` | **No** (`403 entitlement_expired`) | `valid_until <= now()` (enforced dynamically at check time even before a background sweep updates `status`) |
| `suspended` | **No** (`403 entitlement_suspended`) | Temporarily paused by Platform Admin (e.g., billing hold or compliance review) |
| `revoked` | **No** (`403 entitlement_revoked`) | Permanently terminated by Platform Admin with `revocation_reason` |

### 3.2 Enforcement Rules

1. **Dynamic Time Check:** An entitlement check is valid **only** when:
   `status == 'active' AND valid_from <= utc_now() AND (valid_until IS NULL OR valid_until > utc_now())`.
2. **Backend Dependency (`require_agent_entitlement(agent_key)`):** Every agent-specific API route (and future 3C/3D/3E background job) must invoke this dependency after workspace membership and RBAC checks.
3. **Provisioning Boundary:** Customers **cannot** call any public API to grant, extend, or reactivate entitlements. For Phase 3B development and pilot onboarding, entitlements are granted only via a separate Platform Admin script/CLI or internal admin-authenticated endpoint with mandatory `audit_events` logging.
4. **Future Billing Hook:** `grant_source` and `external_subscription_ref` (optional nullable text) prepare the schema for Razorpay/Stripe webhook integration in a future phase without implementing any payment gateway now.
