# Security Threat Model (Phase 3B)

**Status:** Proposed — Awaiting Founder Approval
**Date:** 11 December 2026

---

## 1. Threat Matrix, Mitigations, and Acceptance Tests

| # | Threat | Mitigation | Mandatory Acceptance Test |
|---|---|---|---|
| T-01 | **Account takeover / weak passwords** | If Supabase Auth: provider password policy + brute-force protection + TOTP MFA (`aal2`) readiness. If Self-Hosted: `pwdlib[argon2]` (Argon2id), min length ≥ 12, rate-limited login. | Reject weak passwords; reject invalid credentials with uniform `401`; verify rate-limit `429` on repeated failures. |
| T-02 | **Session theft / XSS token exfiltration** | Short-lived JWTs (or `HttpOnly; Secure; SameSite=Lax` cookies if self-hosted), strict CSP, no sensitive tokens in `localStorage` if cookie-based, explicit logout/revocation. | Verify expired, tampered, and revoked tokens/sessions are rejected (`401`). |
| T-03 | **Token misuse (alg=none, wrong aud/iss)** | `PyJWT` explicit `algorithms=["RS256"/"ES256"]`, strict `audience` and `issuer` validation, JWKS key-ID (`kid`) matching. | Negative test with `alg=none`, wrong `aud`, wrong `iss`, and expired `exp` → `401`. |
| T-04 | **Account enumeration** | Uniform responses and timing on login, forgot-password, and registration conflicts (or generic verification notice). | Verify `/login` and `/forgot-password` return identical HTTP status/shape for existing vs. non-existing emails. |
| T-05 | **CSRF & CORS abuse** | Explicit `CORSMiddleware` allowlist (no `*` wildcard with credentials). If cookie sessions are used: `SameSite=Lax` + double-submit or synchronizer CSRF token on state-changing requests. | Verify cross-origin preflight from unapproved origin is rejected; verify state-changing request without CSRF token fails (if cookie-auth). |
| T-06 | **Broken Object-Level Authorization (BOLA) / Cross-tenant leakage** | Backend derives `user_id` from verified token; resolves `workspace_id` membership on every request; sets `SET LOCAL app.current_workspace_id` for PostgreSQL RLS (`NOBYPASSRLS`). | Negative tests: User A requests User B's workspace, members, and CFO Agent landing → `403`, zero data leaked. |
| T-07 | **Privilege escalation** | Role checks on every endpoint; `Admin` blocked from modifying `Owner`; users blocked from changing own role. | Negative tests: `Viewer`/`Analyst` calling `PATCH /workspaces/{id}` → `403`; `Admin` attempting `Owner` demotion → `403`. |
| T-08 | **Entitlement bypass / self-granting** | No customer API to create/modify `agent_entitlements`; dynamic `valid_until > utc_now()` check on every agent request. | Negative tests: `Owner` attempting entitlement grant → `403`/`404`; expired, suspended, revoked entitlement → `403` with specific code. |
| T-09 | **SQL / Template Injection** | SQLAlchemy parameterized queries only; Pydantic strict input validation; no raw string SQL interpolation. | Parameterized query inspection + SQLi payload test on workspace name/slug/email inputs. |
| T-10 | **Sensitive log exposure & production access logs** | Retain `SafeErrorMiddleware` (route template + exception class only). **Mandatory 3A carry-forward:** Configure Uvicorn/reverse-proxy access logging to **omit query strings, auth headers, cookies, emails, and financial payloads**, and never place PII/tokens in URL paths. | Live Uvicorn test verifying `SafeErrorMiddleware` + access-log sanitizer emit zero tokens, emails, or exception messages. |
| T-11 | **Database credential exposure** | Env-only `DATABASE_URL` via `validate_database_url()`, separate `agentcloud_migrator` vs. `agentcloud_app` roles, `.env` gitignored. | Verify no credentials in repo; verify `agentcloud_app` cannot `ALTER TABLE` or `BYPASSRLS`. |
| T-12 | **Audit event tampering** | `agentcloud_app` DB role granted `INSERT, SELECT` only on `audit_events` (`REVOKE UPDATE, DELETE`). | Negative DB test: `agentcloud_app` attempting `UPDATE`/`DELETE` on `audit_events` fails with PostgreSQL permission error. |
| T-13 | **Data retention & deletion failures** | Soft-delete immediately revokes access (`status = 'pending_deletion'`); documented hard-delete/anonymization workflow before real customer onboarding. | Test that soft-deleted user/workspace is immediately denied access (`401`/`403`). |
