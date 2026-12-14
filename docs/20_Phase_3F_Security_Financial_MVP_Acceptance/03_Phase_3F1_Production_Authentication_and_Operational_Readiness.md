# Phase 3F.1 — Production Authentication and Operational Readiness (`Phase 3F.4`)

**Status:** Planning only. **Zero paid provisioning, external accounts, or deployment authorized.**

## 1. Live Authentication & Identity Gates (`IS-03`–`IS-05`, `SR-07`)
- Live Supabase Auth project (separate dev/staging/prod), issuer/JWKS/audience lock, ES256 verification.
- Email verification & transactional SMTP provider (SPF/DKIM/DMARC, zero PII in logs).
- Token refresh, server-side logout, `logout-all`, and cross-device revocation SLA testing.
- Production frontend build explicitly configured with `VITE_ENABLE_DEV_TOKEN_AUTH` unset/false.

## 2. Operational & Compliance Readiness Checklist
| Area | Required Deliverable | Blocks |
|---|---|---|
| **Secrets Management** | Vault/env injection, rotation runbook, zero secrets in git/logs | Pilot & Launch |
| **Data Residency** | Confirm India/region PostgreSQL & auth hosting matching customer promises | Pilot & Launch |
| **Retention & Deletion** | Workspace archive, snapshot retention, cryptographic/hard deletion SOP & audit trail | Pilot & Launch |
| **Backup & Restore** | Encrypted automated backups + tested restore drill (RPO/RTO recorded) | Pilot & Launch |
| **Monitoring & Alerting** | Error-rate, DB pool, audit-failure (`53300`), auth-failure & latency alerts (zero financial payload logs) | Pilot & Launch |
| **Deployment & Rollback** | Blue/green or atomic release + tested Alembic migration rollback/forward-fix procedure | Pilot & Launch |
| **Incident Response** | Breach notification SLA, credential revocation runbook, orphaned-workspace SOP (`WD-08`) | Pilot & Launch |
| **Pilot Consent (`WD-07`)** | Out-of-band consent log for pilot; in-app acceptance before open public registration | Commercial Launch |
| **Multi-Operator (`ED-F01`)** | Individual DB operator credentials + DB principal logging | Commercial Launch |
