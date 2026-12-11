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
| ADR-007 | Error/log policy | ASGI middleware returns a generic 500, emits a JSON event with route template and exception class only, and contains unexpected exceptions before the ASGI server sees them | Selected for foundation; no payload, exception message, traceback, or raw path is logged; local middleware tests pass; live Uvicorn logging remains unverified |
| ADR-008 | Identity and tenant model | No implementation in 3A | Open for 3B; explicit authentication/authorization architecture required |
| ADR-009 | Database/hosting | No production database or hosting selected | Open; no paid provisioning or deployment authorized |
| ADR-010 | Financial contract | Phase 2 contract is historical evidence only, not production logic | Corrected requirements are gates for 3C/3D; no calculation code in 3A |
| ADR-011 | AI provider | No provider or invocation in 3A | Open; external AI requires data/privacy/security approval |
| ADR-012 | CI boundary | Existing pull-request workflow remains no-install Python syntax only; a separate manual workflow consumes committed locks and targets a protected `dependency-installation` GitHub Environment | Selected due install restriction; configure required reviewers before use; workflow has not been run |

## Consequences

The health skeleton can run without a database. It cannot prove readiness of future services or tenant boundaries. The chosen dependency versions and clean-install compatibility remain unverified until the separate package approval and install step. A future architecture decision must revisit these choices before staging/production use.
