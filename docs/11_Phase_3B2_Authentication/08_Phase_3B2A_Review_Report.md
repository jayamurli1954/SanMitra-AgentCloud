# Phase 3B.2A Architecture Review Report

**Status:** **Complete — Draft PR Ready for Independent Review & Founder Approval**
**Branch:** `phase3b2/auth-architecture-design`
**Baseline `main`:** `a0b10d01fb2ca17737aa62112a9200181af42b13` (Phase 3B.1 closed)
**Date:** 11 December 2026
**Additional Expenditure:** **₹0 / $0**

---

## 1. Repository Baseline Verification
- Local `main` synchronized with `origin/main` at `a0b10d01fb2ca17737aa62112a9200181af42b13`.
- `backend/.env` remains intact, gitignored (`.gitignore:2:.env`), untracked, and NTFS ACL-protected (`AreAccessRulesProtected : True`).
- Existing PostgreSQL databases, roles, `D:\sanmitra_unified-Next`, `D:\SSDV`, and Render infrastructure untouched.

## 2. Key Architecture & Feasibility Findings
1. **Supabase Feasibility (`11 Dec 2026`, `supabase.com`):**
   - Free tier includes **50,000 MAU** (`$0/mo`), but pauses after 1 week of inactivity; Pro tier is **$25/mo** (`100,000 MAU` included, `$0.00325/MAU` overage, no pause, 7-day backups). At 100–50,000 MAU, MAU overage is **$0**.
   - **Mumbai (`ap-south-1`):** Available; DB, Auth data, and backups stay in-region, while platform billing/CDN/central telemetry operate globally (`IS-05` DPA/log-drain gate preserved before production).
   - **Default SMTP Limitation:** Capped at **2 emails/hour** and **Team members only**; Custom SMTP (e.g., AWS SES `ap-south-1`) is mandatory before external user testing.
2. **Explicit `IS-03` Resolution:** Supabase `signOut()` revokes refresh tokens only; access JWTs remain valid until `exp`. Phase 3B.2D will add a PostgreSQL `auth_sessions` registry (`FORCE RLS` + `SECURITY DEFINER` lifecycle functions) so `logout` and `logout-all` immediately invalidate active access JWTs before `exp`.
3. **Repository Discrepancies Reconciled:**
   - Reconciled `05_API_and_Frontend_Contracts.md` vs. preliminary 3B.2 endpoint list: adopt direct client SDK auth + `/api/v1/auth/{session,me,logout,logout-all}` (`ADR-013`).
   - Identified `uq_users_email_lower` collision risk in `upsert_identity_user()` (handled via `409 Conflict`, no auto-merge).
   - Identified missing `PyJWT[crypto]` and runtime `httpx` in `backend/requirements.txt` (requires separate dependency approval before 3B.2B).

## 3. Independent Review Corrections (`AR-01`–`AR-08`)
All eight review observations (`AR-01`–`AR-08`) are addressed at the design level and mapped in [10_Independent_Architecture_Review_Response.md](10_Independent_Architecture_Review_Response.md), including terminal session-revocation state (`AR-01`), `users.session_revoked_after` + `session_created_at` checks (`AR-02`), authoritative `email_confirmed_at` verification (`AR-03`), `resolve_active_session()` RLS bootstrap (`AR-04`), immutable 7-day `expires_at` (`AR-05`), `LocalTestAuthProvider` production block (`AR-06`), `AuthProvider.revoke_provider_session(access_token, scope)` + in-memory token storage (`AR-07`), and `PyJWT[crypto]`/`httpx==0.29.0` + Supabase ToS vs. Pro operational clarification (`AR-08`).

## 4. Unresolved Design / Pre-Production Questions
1. Exact Supabase access-token TTL configuration (provisional default `600s`) when a dev project is eventually authorized.
2. Custom SMTP provider selection (`AWS SES ap-south-1` vs. Resend) and DPA/subprocessor sign-off (`IS-05`) prior to Phase 3F/4.
3. Dependency approval for `PyJWT[crypto]` (e.g., `2.10.1`, MIT + `cryptography` Apache-2.0/BSD-3-Clause) and promoting `httpx==0.29.0` (BSD-3-Clause, already in `requirements-dev.lock`) to `backend/requirements.txt` prior to Phase 3B.2B.
