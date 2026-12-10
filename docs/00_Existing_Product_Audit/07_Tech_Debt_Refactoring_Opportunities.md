# Technical Debt & Refactoring Opportunities

## SanMitra Technologies — Code Quality, Architecture Debt, and Modernization Opportunities

---

## 1. Architecture-Level Debt

### 1.1 Dual Database Coordination Complexity
**Location**: `temple/service.py`, `housing/service.py`
**Issue**: Manual compensating transactions for MongoDB↔PostgreSQL writes
```python
# Current pattern (repeated in 4+ places)
await mongo_collection.insert_one(doc)
try:
    await post_journal_entry(...)
except Exception:
    await mongo_collection.delete_one({"_id": doc["_id"]})
    raise
```
**Impact**: 
- No true atomicity — intermediate states visible
- Rollback logic duplicated across modules
- Hard to test failure scenarios
**Refactoring**: Implement saga pattern with outbox table or transactional outbox

### 1.2 Feature Flag Proliferation
**Location**: `config.py:199-290` (90+ flags)
**Issue**: 
- Flags scattered across products without clear ownership
- Some flags control identical behavior (e.g., `AGENTS_AI_ENABLED` vs `OFFICEMITRA_AI_ENABLED`)
- No flag lifecycle management (deprecation, cleanup)
**Refactoring**: 
- Group flags by product/domain
- Add flag metadata (owner, deprecation date, rollout %)
- Use LaunchDarkly-style flag service

### 1.3 Module Registry Tight Coupling
**Location**: `app/core/modules/registry.py`, `config.py:175-185`
**Issue**: 
- Module definitions duplicated in code and config
- `office_ai.agents` sub-module special-cased
- No declarative module manifest
**Refactoring**: Single source of truth (YAML/JSON manifest) → code generation

---

## 2. Code Organization Debt

### 2.1 Large File Modularization (In Progress)
**Location**: `app/modules/business/router.py` (258 lines, routes split to `routes/`)
**Status**: ✅ Modularization plan documented in `docs/operations/LARGE_FILE_MODULARIZATION_PLAN.md`
**Remaining**: 
- `app/modules/legal/proactive_service.py` (600+ lines) — candidate for split
- `app/modules/legal/workflow_service.py` (400+ lines) — candidate for split
- `app/modules/office_ai/agents/morning_brief.py` (350+ lines) — candidate for split

### 2.2 Legal Module Compatibility Layer
**Location**: `app/modules/legal_compat/`
**Issue**: Duplicate/parallel implementation (`legal_compat/service.py` vs `legal/`)
**Status**: Likely legacy — needs consolidation or clear separation rationale

### 2.3 Mandir/Housing Compat Modules
**Location**: `app/modules/mandir_compat/`, `app/modules/housing_compat/`
**Issue**: Similar to legal_compat — parallel implementations
**Action**: Audit and consolidate or document purpose

---

## 3. Code Quality Issues

### 3.1 Async/Await Inconsistencies
**Examples**:
- `app/main.py:267-334` — Workers started with `create_task` but no exception handling wrapper
- Some service functions `async` but call sync PG operations (SQLAlchemy async required)
- `bank_recon.py` — Pure functions sync, wrappers async (good pattern, but not enforced)

### 3.2 Error Handling Patterns
**Issues**:
- Bare `except Exception:` in multiple services (temple, housing, bank_recon)
- Inconsistent error types — some use `HTTPException`, others custom exceptions
- No centralized error taxonomy

### 3.3 Type Hint Coverage
**Status**: Good in new modules (office_ai, legal workflows), sparse in legacy (accounting, business routes)
**Gaps**:
- `app/accounting/service.py` — minimal type hints
- `app/modules/business/routes/*.py` — inconsistent
- MongoDB dict access untyped (e.g., `row.get("field")`)

### 3.4 Magic Numbers & Strings
**Examples**:
- `bank_recon.py:15` — `SUGGEST_DATE_WINDOW_DAYS = 7`
- `proactive_service.py:292` — `LOOKAHEAD_DAYS = 7`
- `proactive_service.py:463` — `DORMANT_DAYS = 45`
- Account codes hardcoded in temple/housing services
**Refactoring**: Move to config or constants module

---

## 4. Testing Debt

> **Correction**: an earlier version of this document claimed there were no tests and no CI. That was false. The repositories contain a substantial suite. The debt is not absence; it is unknown coverage and uneven depth.

### 4.1 Test Suite Reality
- **Unified backend**: 596 test files under `D:\sanmitra_unified-Next\tests\`, covering accounting, GST, TDS, bank reconciliation, legal stages 3–6, MandirMitra, GruhaMitra, OfficeMitra, auth, security, and tenant isolation.
- **SSDV**: 65 test files under `D:\SSDV\tests\`, covering MIS, forecast, Tally, GST, MSME 43B(h), licensing, and desktop packaging.
- **Frontend**: Jest configuration plus 8 Playwright e2e files under `frontend/e2e/`.
- **CI**: 15 GitHub Actions workflows, including `ci.yml`, `codeql.yml`, `semgrep.yml`, `security-trivy.yml`, `global-e2e-playwright.yml`, `daily-ops-check.yml`, and Render/Vercel deploy pipelines.
- **Repository history**: 876 commits in `sanmitra_unified-Next` (latest tag `backend-v1.3.0`), 15 commits in `SSDV` (tag `v1.0.0`). See `15_GitHub_CI_Evidence.md`.

### 4.2 Remaining Testing Gaps
**Unknown, not absent**:
- Line/branch coverage percentage is not measured in this audit.
- AI narration and provider-failure paths may be lightly covered.
- Cross-database rollback failure injection (Mongo write succeeds, PG post fails) is hard to test and may be incomplete.
- Frontend visual/accessibility coverage is not assessed.
- No evidence of load/performance tests.

### 4.3 Testability Patterns
**Good**: Pure compute functions (`assemble_financial_health`, `assemble_cash_flow_forecast`, `_candidate_alerts`) are easily unit tested, and tests exist for them (`test_financial_health.py`, `test_cash_flow_forecast.py`, `test_legalmitra_stage4_proactive.py`).
**Watch**: Database-dependent services without repository abstraction, workers coupled to global state, and AI calls that need deterministic mocks.

### 4.4 Integration Test Infrastructure
**To verify**:
- Whether Testcontainers (or equivalent) is used for MongoDB/PostgreSQL.
- Whether fixtures cover tenant, accounting entity, and chart-of-accounts setup.
- Whether API contract tests run in CI on every PR.

---

## 5. Dependency & Supply Chain Debt

### 5.1 Pinned Versions
**Location**: `requirements.txt` / `pyproject.toml` (not inspected)
**Risk**: Unpinned or loosely pinned dependencies
**Action**: Generate `pip-tools` compiled requirements with hashes

### 5.2 Duplicate Logic Across Repos
**SSDV vs Unified Backend**:
- `MisSnapshot` (SSDV) vs `Financial Health` KPIs (Unified) — similar formulas, separate implementations
- `CashForecast` (SSDV) vs `Cash Flow Forecast` (Unified) — similar models
- Tally ingestion logic duplicated
**Refactoring**: Extract shared compute library (`sanmitra-compute` package)

### 5.3 Internal Package Structure
**Current**: No internal packages — all code in monorepo directories
**Refactoring**: 
```
sanmitra-compute/      # Pure financial compute (KPIs, forecasts, GST)
sanmitra-ledger/       # Ledger posting, journal entries, allocations
sanmitra-tenant/       # Multi-tenant context, auth, modules
sanmitra-agents/       # Agent runtime, snapshot, delivery
sanmitra-legal/        # Legal practice, workflows, research
sanmitra-temple/       # Donation/seva domain logic
sanmitra-housing/      # Maintenance domain logic
```

---

## 6. Observability Debt

### 6.1 Logging
**Current**: Standard library `logging`, no structured logging
**Gaps**:
- No correlation IDs across requests
- No log levels per module (all INFO)
- Workers log to stdout only

### 6.2 Metrics
**Current**: No Prometheus/OpenTelemetry instrumentation found in `app/`. There is a `daily-ops-check.yml` workflow and an `ops-agents/` area, but application-level request/business metrics are not evident.
**Missing**:
- Request latency, error rates (per tenant, per endpoint)
- Business metrics (vouchers posted, GST returns filed, alerts generated, donations recorded)
- AI token usage and cost per run
- Worker lag and run duration
- Frontend Core Web Vitals and funnel analytics

### 6.3 Tracing
**Current**: No OpenTelemetry tracing found in `app/`.
**Need**: Distributed tracing across:
- Frontend (Vercel) → API (Render) → Service → DB
- Worker → Service → DB
- AI calls (Anthropic, Gemini, Tavily)
- Cross-product flows (Mandir/Gruha → MitraBooks ledger)

---

## 7. Documentation Debt

### 7.1 API Documentation
**Current**: FastAPI auto-generated OpenAPI (Swagger UI at `/docs`)
**Gaps**:
- No endpoint descriptions/summaries in most routes
- No request/response examples
- No authentication documentation in OpenAPI
- No versioning strategy documented

### 7.2 Architecture Decision Records (ADRs)
**Current**: None found
**Need**: Document key decisions:
- Dual database rationale
- Compensating transaction pattern
- AI narration guardrails
- Module enablement model
- Tally integration approach

### 7.3 Runbooks
**Current**: None found
**Need**: Operational runbooks for:
- Worker failures
- Ledger reconciliation mismatches
- AI provider outages
- Tenant onboarding/offboarding

---

## 8. Refactoring Priority Matrix

| Refactoring | Effort | Risk | Impact | Priority |
|-------------|--------|------|--------|----------|
| Extract shared compute library | High | Medium | High (dedupe SSDV/Unified) | 🔴 Critical |
| Saga pattern for cross-DB writes | Medium | High | High (data integrity) | 🔴 Critical |
| Measure coverage; deepen untested compute/AI/rollback paths | Medium | Low | High (confidence) | 🟠 High |
| Structured logging + correlation IDs | Low | Low | High (debuggability) | 🟠 High |
| Feature flag consolidation | Medium | Low | Medium (maintainability) | 🟠 High |
| Legal compat module consolidation | Medium | Medium | Medium (clarity) | 🟠 High |
| Type hint enforcement (mypy CI) | Low | Low | Medium (quality) | 🟡 Medium |
| OpenTelemetry tracing | Medium | Low | High (observability) | 🟡 Medium |
| ADR documentation | Low | Low | Medium (knowledge) | 🟡 Medium |
| Modularize proactive_service.py | Low | Low | Low (code health) | 🟢 Low |
| Modularize workflow_service.py | Low | Low | Low (code health) | 🟢 Low |
| Modularize morning_brief.py | Low | Low | Low (code health) | 🟢 Low |

---

## 9. SSDV-Specific Technical Debt

| Issue | Location | Impact |
|-------|----------|--------|
| Single-tenant architecture | All SSDV modules | Cannot reuse directly in multi-tenant AgentCloud |
| Streamlit UI coupled to compute | `officemitra/app.py` | Hard to extract headless API |
| Ollama LLM hardcoded | `ask/__init__.py` | Not swappable for cloud LLMs |
| File-based config | `policy.py`, `runway.py` | No dynamic config per tenant |
| No auth/multi-tenancy | Entire SSDV | Requires full rewrite for SaaS |

---

## 10. Verification Status

- ✅ Architecture debt identified via cross-module pattern analysis
- ✅ Code organization debt verified via file size and modularization plan
- ✅ Code quality issues verified via direct source inspection
- ✅ Test suite verified present: 596 unified tests, 65 SSDV tests, 8 Playwright e2e files
- ✅ CI verified present: 15 GitHub Actions workflows (CI, CodeQL, Semgrep, Trivy, e2e, deploy)
- ✅ Coverage percentage **not measured** — treat as unknown, not zero
- ✅ Dependency duplication confirmed: SSDV vs Unified compute logic
- ✅ Observability gaps verified for application-level metrics/tracing/structured logging (no Prometheus/OpenTelemetry/structlog/Sentry found in `app/`)
- ✅ Documentation gaps verified for ADRs and runbooks; API docs are auto-generated
- ✅ SSDV-specific debt verified via standalone architecture inspection