# Proposed Architecture Decision Records (Phase 3B.2A)

**Status:** Proposed (Pending Independent Review & Founder Approval)
**Date:** 11 December 2026

---

## ADR-013: Direct Client SDK Authentication with Backend Session Endpoints
- **Context:** Phase 3B.0 (`05_API_and_Frontend_Contracts.md`) and the preliminary 3B.2 blueprint differed on whether FastAPI proxies `/register`/`/login`/`/password/*`.
- **Decision:** Use Supabase Auth client SDK directly for signup, login, email verification, refresh, and password recovery; FastAPI exposes `/api/v1/auth/{session,me,logout,logout-all}` behind `AuthProvider` JWKS verification.
- **Consequences:** User passwords never traverse FastAPI; native Supabase rate-limiting/CAPTCHA apply at `/auth/v1/*`; switching providers later requires updating only the thin frontend SDK adapter and `AuthProvider` implementation.

## ADR-014: PostgreSQL `auth_sessions` Tombstones & `session_revoked_after` Cutoff (`IS-03`)
- **Context:** Supabase `signOut()` revokes refresh tokens, leaving issued asymmetric JWTs valid until `exp`, and `logout-all` must also block unregistered provider sessions.
- **Decision:** Add `public.auth_sessions` (`FORCE RLS`) and `public.users.session_revoked_after` (in Phase 3B.2D), managed exclusively via `SECURITY DEFINER` functions (`resolve_active_session`, `register_auth_session`, `revoke_auth_session`, `revoke_all_user_sessions`; `REVOKE ALL FROM PUBLIC`). Revoked/expired tombstones are retained until the provider session is conclusively invalidated or max provider lifetime elapses; `expires_at` is anchored to `authenticated_at` (`session_created_at`) and immutable; `register_auth_session()` and `revoke_all_user_sessions()` serialize on `public.users FOR UPDATE` and require session-bound `session_created_at > session_revoked_after` (failing closed if absent).
- **Consequences:** Immediate single-session and all-session revocation before `exp`, zero per-request Supabase calls, and deterministic `FC-01`/`FC-02`/`FC-03`/`FC-06` enforcement.

## ADR-015: Fail-Closed Email Collision Handling in Identity Synchronisation
- **Context:** `users` enforces both `uq_users_provider_subject` and `uq_users_email_lower`.
- **Decision:** Never auto-merge accounts by email alone; catch `uq_users_email_lower` violations during `upsert_identity_user()` and return `409 Conflict`.
- **Consequences:** Prevents email-based pre-hijacking/account takeover across providers.

## ADR-016: Ephemeral Asymmetric Keypairs (`LocalTestAuthProvider`) for CI & Dev Testing
- **Context:** Phase 3B.2B–3B.2F must run without Supabase provisioning or external network calls in Linux CI.
- **Decision:** Implement `LocalTestAuthProvider` using ephemeral in-memory ES256/RS256 keypairs and mock JWKS in tests.
- **Consequences:** Zero-cost (`₹0`), deterministic, offline-capable security testing of signature verification, `kid` rotation, `iss`/`aud`/`exp`/`nbf`, and `IS-03` revocation.
