# Phase 3A - Application Foundation and Engineering Architecture

**Status:** Initial implementation merged; corrective pass in progress; final Phase 3A acceptance pending
**Initial implementation branch:** `phase3a/application-foundation`
**Corrective branch:** `phase3a/foundation-corrections` from merged `main` commit `fa9aae94d4eafe50ed3c1821b313fb5a13ead40a`
**Phase boundary:** Phase 3A only. No Phase 3B-3F work is authorized by this document.

## 1. Objective

Establish the smallest maintainable foundation for the independent CFO Agent product: backend and frontend skeletons, a liveness/connectivity path, environment configuration, database/migration scaffolding, safe errors/logging, focused tests, CI foundation, and local setup documentation. This is engineering scaffolding, not a customer-ready product.

## 2. Scope ledger

| Item | Phase 3A treatment |
|---|---|
| Backend | FastAPI application boundary with `/api/health` liveness route |
| Frontend | React + TypeScript + Vite shell; local health request through same-origin dev proxy |
| Data | SQLAlchemy declarative base and explicit engine factory; Alembic migration scaffold; no model, automatic connection, or migration execution |
| Configuration | Environment-based development config; no secret values committed |
| Errors/logging | Generic client error for unexpected failures; JSON log event with route template and exception class; ASGI middleware contains the exception; never log request bodies, financial values, exception messages, tracebacks, or secrets; runtime Uvicorn access logging must be explicitly disabled or sanitized to avoid raw paths |
| CI | Pull-request workflow remains no-install syntax only; dependency workflow requires committed hash-locked Python/Node dependencies and a GitHub Environment with required reviewers |
| Tests | Focused backend tests in the approved isolated development environment; Phase 2 tests remain separate synthetic evidence |
| Dependencies | Founder-approved development package set installed from exact hashed locks; audits and frontend build passed. Production dependency approval remains open. |
| Product features | Authentication, workspace/tenant isolation, entitlements, ingestion, analysis, brief, reports, production operations all deferred |

## 3. Approved direction vs proposed engineering choices

**Approved direction:** AgentCloud is a separate commercial product; CFO Agent with integrated Business Brief is the first offer; reference repositories are read-only; calculations are deterministic; no real customer data, paid service, production deployment, or external AI in this phase.

**Phase 3A implementation choices (proposed and reversible):** Python/FastAPI service, React/TypeScript/Vite browser client, SQLAlchemy/Alembic persistence boundary, a local development origin proxy, and a modular monolith. These choices support a small vertical slice but do not settle production hosting, database vendor, identity provider, tenant schema, encryption/key management, retention, subscription provider, or AI provider.

## 4. Service shape and trust boundaries

```text
Browser shell -- same-origin /api proxy (local development only) -- FastAPI
                                                              |
                                                        explicit future DB engine
```

The current health response indicates process liveness only; it does not imply database readiness, identity, tenant context, or service availability. The database engine factory is inert until explicitly called. Alembic is a schema-change tool only; no migration has been generated or run. Production topology must be decided before deployment.

## 5. Security baseline and limitations

- No CORS wildcard, authentication bypass, tenant identity, or customer-data handling is introduced.
- Error responses do not expose exception details. Logs exclude request payloads and exception messages. After response start, failures abort the stream and surface only a sanitized server exception. Uvicorn access logging was disabled during live error verification; production access-log policy remains open.
- The health route is intentionally unauthenticated and reveals only a generic liveness status. Before production use, availability probing, rate exposure, and health endpoint policy need an operational decision.
- Alembic requires an explicit `DATABASE_URL`; it treats an unset `AGENTCLOUD_ENV` as production for migration safety. SQLite migrations are allowed only when the environment is explicitly `development` or `test`.
- No claim of tenant isolation, encryption at rest, authorization, secure file handling, or production readiness is made.
- The development package set was clean-installed from hashed locks and audited locally. Results do not constitute production dependency approval; see the verification report.

## 6. Acceptance evidence

Phase 3A final acceptance remains pending until the corrective PR is independently reviewed. The merged initial PR is historical implementation evidence, not final phase acceptance. Backend tests and compile checks must be reported from actual runs. Local frontend build and live browser verification passed after dependency approval; the protected GitHub dependency workflow remains pending administrator verification. The corrective PR must remain unmerged for independent review.

## 7. Deferred phase boundaries

- **3B:** approved identity/session, account/company/workspace model, role matrix, consent/revocation, entitlements, and negative authorization tests.
- **3C:** accepted workbook contract, upload security limits, quarantine/temp lifecycle, formulas/external content policy, parser limits, row-level lineage and adversarial workbook tests.
- **3D:** corrected unknown-due-date handling, optional/mismatched control totals, negative/credit balance policy, deterministic golden tests, source traceability, and Business Brief output.
- **3E:** authenticated customer UX, scoped report history/downloads, accessibility and report leakage tests.
- **3F:** cross-tenant and entitlement bypass tests, retention/deletion, backup/restore, operational runbooks, privacy review, and MVP acceptance.

No work on those phases should be inferred from this scaffolding.

## Controlled verification update (11 December 2026)

Local dependency, backend, frontend, browser-proxy, and loopback Uvicorn checks are recorded in `04_Phase_3A_Implementation_Report.md`. Final Phase 3A acceptance still requires independent PR review and a dependency workflow run after an administrator verifies `dependency-installation` required-reviewer protection. No Phase 3B work is authorized.
