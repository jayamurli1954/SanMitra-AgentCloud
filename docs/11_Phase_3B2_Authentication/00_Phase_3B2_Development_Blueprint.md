# Phase 3B.2 Development Blueprint — Authentication, Identity & Session Management

**Status:** Proposed (Phase 3B.2A Architecture & Feasibility — Pending Independent Review & Founder Approval)
**Branch:** `phase3b2/auth-architecture-design`
**Baseline `main`:** `a0b10d01fb2ca17737aa62112a9200181af42b13` (Phase 3B.1 formally closed via PR #7 and PR #8)
**Date:** 11 December 2026
**Expenditure Target:** ₹0 / $0 in Phase 3B.2A–3B.2F development

---

## 1. Executive Objective

Phase 3B.2 transforms SanMitra-AgentCloud's verified PostgreSQL 16 + RLS foundation (Phase 3B.1) into an authenticated multi-tenant platform. Supabase Auth (Mumbai `ap-south-1`, `DR-01`) handles external user authentication behind a provider-independent `AuthProvider` interface, while SanMitra-AgentCloud retains full authority over business identities (`users`), session revocation (`IS-03`), workspaces, RBAC, agent entitlements, and audit logging.

---

## 2. Repository Baseline & Reconciled Discrepancies

Inspection of `main` (`a0b10d01`) identified the following exact baseline facts and discrepancies between the preliminary blueprint and the existing codebase:

1. **API Prefix (`backend/app/main.py`):** The existing router is mounted at `/api` (`health_router` at `/api/health`). Phase 3B.2 will mount versioned authentication endpoints under `/api/v1` while preserving `/api/health`.
2. **Auth Endpoint Model (`docs/09_Phase_3B_Architecture/05_API_and_Frontend_Contracts.md` vs. Blueprint Section 7):** Phase 3B.0 (`05_API_and_Frontend_Contracts.md`) specified client-side Supabase SDK auth (`signup`/`login`/`password reset`) with FastAPI exposing `GET /api/v1/me` and `POST /api/v1/auth/logout-audit`, whereas the preliminary 3B.2 blueprint listed `/api/v1/auth/register`, `login`, `refresh`, `logout`, `password/reset`, `password/update`, `GET /api/v1/auth/me`, and `GET /api/v1/auth/session`. **Resolution:** Adopt **direct client SDK authentication to Supabase Auth** (so user passwords never traverse FastAPI unnecessarily) paired with FastAPI endpoints for **verified session establishment, server-side logout/revocation (`IS-03`), current-user profile, and session status** (detailed in `06_API_Contract.md`).
3. **Database Schema (`backend/app/db/models.py` & `20261211_0002`):** `users` already has `(auth_provider, provider_subject)` (`uq_users_provider_subject`) and `lower(email)` (`uq_users_email_lower`), and `public.upsert_identity_user()` is already restricted to `agentcloud_auth_sync` with `SR-07` protection (never reactivates `suspended`/`deleted` users). **Gap:** No `auth_sessions` table exists yet to enforce immediate revocation (`IS-03`), and `upsert_identity_user()` needs explicit handling if an email collides across distinct `(auth_provider, provider_subject)` pairs.
4. **Python Dependencies (`backend/requirements.txt`):** Currently locked to `alembic`, `fastapi`, `SQLAlchemy`, `uvicorn`, and `psycopg[binary]`. `PyJWT[crypto]` (for asymmetric JWKS validation) and runtime `httpx` (for JWKS/provider calls; currently in `requirements-dev.txt` only) are **not** in `requirements.txt` and will require separate dependency approval before Phase 3B.2B installation.

---

## 3. Subphase Structure

| Subphase | Scope | Gate |
|---|---|---|
| **3B.2A** | Architecture, Supabase feasibility, threat model, API contract, roadmap | **Current (Docs/Research only)** |
| **3B.2B** | `AuthProvider` interface, config, JWKS/`PyJWT` verification, FastAPI auth dependencies | Pending 3B.2A approval + package approval |
| **3B.2C** | Identity lifecycle, `agentcloud_auth_sync` caller integration, verified `GET /api/v1/auth/me` | Pending 3B.2B |
| **3B.2D** | `auth_sessions` migration, session registration, single/all-session logout, revocation (`IS-03`) | Pending 3B.2C |
| **3B.2E** | PostgreSQL RLS context integration, pool-reset safety, audit events | Pending 3B.2D |
| **3B.2F** | Negative security tests, 47+ existing regression tests, Linux CI, Founder acceptance | Pending 3B.2E |

---

## 4. Carried-Forward Security Gates

- **`IS-03`:** Immediate session revocation & logout enforcement via server-side `auth_sessions` registry (not short JWT `exp` alone).
- **`IS-04`:** Identity derived exclusively from cryptographically verified server-side JWTs; client-supplied headers/IDs/roles rejected.
- **`IS-05`:** Regional data residency (`ap-south-1` Mumbai) verified before production.
- **`SR-07`:** `upsert_identity_user()` called exclusively by `agentcloud_auth_sync` after JWT verification; `suspended`/`deleted` accounts never reactivated.
- **`C-01`–`C-06`:** Preserved untouched for Phases 3C/3D.
- **No-Touch Boundaries:** Existing `D:\sanmitra_unified-Next`, `D:\SSDV`, legacy PostgreSQL DBs, and Render remain untouched.
