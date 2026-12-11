# Phase 3A Architecture Decisions

This register captures choices for the foundation. “Selected for Phase 3A” does not mean production approval.

| ID | Decision | Phase 3A choice | Status / follow-up |
|---|---|---|---|
| ADR-001 | Service shape | Modular monolith with a separately built browser client and API | Selected for foundation; validate against MVP operations later |
| ADR-002 | API framework | FastAPI, with route modules registered by `create_app()` | Selected for scaffold; factory keeps app construction testable; dependency pins await installation approval |
| ADR-003 | Browser framework | React + TypeScript + Vite, without component library in foundation | Selected for scaffold; package versions await install/security review |
| ADR-004 | Persistence | SQLAlchemy model base + Alembic migration scaffold; no engine at import/startup | Selected as reversible groundwork; production database/vendor open |
| ADR-005 | Local API routing | Vite same-origin `/api` proxy to local backend | Selected for local development only; production routing open |
| ADR-006 | Health semantics | `/api/health` is process liveness only; no dependency checks | Selected; production monitoring/readiness contract open |
| ADR-007 | Error/log policy | ASGI middleware returns a generic 500, emits a JSON event with route template and exception class only, and contains unexpected exceptions before the ASGI server sees them | Phase 3A verified with `access_log=False`; **Phase 3B:** retain `SafeErrorMiddleware` and enforce sanitized production access logging (no query strings, tokens, emails, or financial IDs) |
| ADR-008 | Identity and tenant model | Phase 3A: No implementation | **Phase 3B (Approved DR-01, DR-04, DR-05):** Supabase Auth (Mumbai) behind provider-independent `AuthProvider` interface + 6-table PostgreSQL schema + `agentcloud_app` (`NOBYPASSRLS`) RLS + backend RBAC |
| ADR-009 | Database/hosting | Phase 3A: No production database or hosting selected | **Phase 3B (Approved DR-02, DR-03):** Native local PostgreSQL 16 (Windows dev) + GitHub Actions `postgres:16` service container (Linux CI); staging/production hosting deferred |
| ADR-010 | Financial contract | Phase 2 contract is historical evidence only, not production logic | Corrected requirements are gates for 3C/3D; no calculation code in 3A/3B |
| ADR-011 | AI provider | No provider or invocation in 3A/3B | Open; external AI requires data/privacy/security approval |
| ADR-012 | CI boundary | Phase 3A: Syntax-only PR CI + manual `foundation-dependency-checks.yml` | **Phase 3B (Approved DR-02):** Extend Linux CI with `postgres:16` service container for Alembic + restricted-role RLS/security tests |

## Consequences

The health skeleton can run without a database. It cannot prove readiness of future services or tenant boundaries. The chosen dependency versions and clean-install compatibility remain unverified until the separate package approval and install step. A future architecture decision must revisit these choices before staging/production use.
