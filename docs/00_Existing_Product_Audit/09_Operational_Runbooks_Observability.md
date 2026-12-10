# Operational Runbooks & Observability

## SanMitra Technologies — Current Operations, Monitoring Gaps, and Runbook Requirements

---

## 1. Current Observability Stack

### 1.1 What Exists

| Component | Implementation | Coverage |
|-----------|----------------|----------|
| **Logging** | Python `logging` (stdout) | All services, workers |
| **Health Checks** | `/health`, `/ready` (main.py:125-145) | Liveness, readiness, DB connectivity |
| **Error Tracking** | Unhandled exception logging | Automatic via FastAPI |
| **Startup/Shutdown** | `on_event` handlers (main.py:267-334) | Worker lifecycle, demo bootstrap |
| **Audit Logs** | MongoDB `audit_logs` collection | All mutating operations |

### 1.2 What's Missing

| Capability | Status | Gap |
|------------|--------|-----|
| **Metrics (Prometheus)** | ❌ None | No `/metrics` endpoint, no counters/histograms |
| **Distributed Tracing** | ❌ None | No OpenTelemetry, no correlation IDs |
| **Structured Logging** | ❌ None | Plain text, no JSON, no request IDs |
| **Alerting** | ❌ None | No PagerDuty/Slack/email alerts on errors |
| **Dashboards** | ❌ None | No Grafana/Datadog dashboards |
| **Log Aggregation** | ❌ None | Stdout only, no ELK/Loki/Datadog |
| **Business Metrics** | ❌ None | No KPI tracking (vouchers, GST, alerts, briefs) |
| **AI Cost Tracking** | ⚠️ Heuristic only | Config has cost constants, no actual tracking |

---

## 2. Health Check Details (main.py:125-145)

### 2.1 Liveness (`/health`)
```python
# Returns 200 if process alive
{"status": "ok"}
```

### 2.2 Readiness (`/ready`)
```python
# Checks:
# 1. MongoDB ping
# 2. PostgreSQL execute("SELECT 1")
# 3. Redis ping (if configured)
# Returns 200 if all healthy, 503 otherwise
{"status": "ready", "checks": {"mongo": true, "postgres": true, "redis": true}}
```

### 2.3 Startup Sequence (main.py:267-334)
1. Demo Mandir bootstrap (if enabled)
2. Legal retention cleanup (daily)
3. **Background Workers Started**:
   - `legal_sync_worker` — RAG ingestion (poll 60s)
   - `seva_reminder_worker` — MandirMitra reminders (daily)
   - `ledger_reconciliation_worker` — Mongo↔PG consistency (24h default)
   - `agents_worker` — OfficeMitra scheduled agents (poll)

### 2.4 Shutdown Sequence
- Cancel all worker tasks
- Wait for completion (timeout 30s)
- Close DB connections

---

## 3. Worker Operational Patterns

### 3.1 Claim-Based Scheduling (All Workers)
```python
# Pattern from agents/worker.py, legal_sync_worker, etc.
async def claim_run(tenant_id, job_name, window_start, window_end):
    # Atomic find-and-modify in MongoDB
    # Prevents duplicate runs per tenant per window
    # Returns True if claimed, False if already running/done
```

### 3.2 Worker Failure Modes

| Worker | Failure Mode | Current Behavior | Risk |
|--------|--------------|------------------|------|
| **Legal Sync** | RAG ingest error | Logs error, continues next item | Stuck documents if persistent |
| **Seva Reminder** | WhatsApp/Email send fails | Logs error, continues next tenant | Missed reminders |
| **Ledger Recon** | Mismatch found | Logs warning, no auto-fix | Data drift undetected |
| **Agents** | Agent execution fails | Logs error, marks run failed | Morning Brief not delivered |

### 3.3 Worker Recovery
- **No automatic retry** — failed runs stay failed
- **No dead letter queue** — errors logged only
- **Manual re-run** — via API or direct DB update

---

## 4. Required Runbooks (Not Currently Documented)

### 4.1 Platform Runbooks

| Runbook | Trigger | Key Steps |
|---------|---------|-----------|
| **API Pod Crash Loop** | Pod restarts > 5/min | 1. Check logs for startup errors (config validation) 2. Verify MongoDB/PG connectivity 3. Check JWT_SECRET, critical env vars 4. Scale up replicas |
| **Database Connection Exhaustion** | PG pool > 90%, Mongo > 80% | 1. Check for leaked connections (long queries) 2. Restart PgBouncer 3. Scale API pods 4. Identify runaway worker |
| **Worker Stuck/Dead** | No runs in 2x expected interval | 1. Check worker pod logs 2. Verify claim collection not stuck 3. Restart worker pod 4. Manually clear stale claims |
| **AI Provider Outage** | Anthropic/Gemini/Tavily errors > 50% | 1. Check provider status page 2. Enable fallback (config flags) 3. Disable AI narration features 4. Monitor error rates |

### 4.2 Product-Specific Runbooks

#### MitraBooks
| Runbook | Trigger | Key Steps |
|---------|---------|-----------|
| **GST Return Assembly Timeout** | `/gst-returns/gstr3b` > 30s | 1. Check PG long-running queries 2. Consider incremental assembly 3. Increase timeout for large tenants |
| **Bank Recon Import Hang** | CSV import > 60s | 1. Check file size (limit 10k lines) 2. Verify CSV format detection 3. Check Mongo write latency |
| **Ledger Reconciliation Mismatch** | Worker reports drift | 1. Run manual reconciliation report 2. Identify source (missed webhook, failed rollback) 3. Apply compensating journal entry |

#### LegalMitra
| Runbook | Trigger | Key Steps |
|---------|---------|-----------|
| **Proactive Alert Storm** | 1000+ alerts generated | 1. Check dedupe logic 2. Verify lookahead window config 3. Pause alert generation 4. Bulk dismiss |
| **Workflow Stuck at Human Gate** | Step > 24h in `pending_human` | 1. Notify assigned advocate 2. Check notification delivery 3. Escalate to tenant admin |
| **RAG Ingestion Backlog** | Queue > 1000 docs | 1. Check embedding provider latency 2. Scale sync worker 3. Prioritize high-confidence docs |

#### MandirMitra / GruhaMitra
| Runbook | Trigger | Key Steps |
|---------|---------|-----------|
| **Ledger Posting Failure** | Donation/collection saved but no journal | 1. Check PG error in logs 2. Verify account codes exist 3. Manually post journal entry 4. Delete orphan Mongo doc |
| **Seva Reminder Not Sent** | Devotees report no reminder | 1. Check worker logs 2. Verify Twilio/SMTP credentials 3. Check tenant module enabled 4. Test single tenant manually |

#### OfficeMitra
| Runbook | Trigger | Key Steps |
|---------|---------|-----------|
| **Morning Brief Not Delivered** | Recipients report missing brief | 1. Check agent config enabled 2. Verify claim_run succeeded 3. Check delivery channel (WhatsApp/Email) 4. Verify snapshot data available |
| **Agent Config Drift** | Config changed but not reflected | 1. Check worker poll interval 2. Verify config collection TTL 3. Restart agents worker |

---

## 5. Observability Implementation Plan

### 5.1 Phase 1: Foundation (Week 1-2)
```python
# 1. Structured JSON Logging
import structlog
structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ]
)

# 2. Request Correlation ID Middleware
@app.middleware("http")
async def correlation_id(request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid4()))
    structlog.contextvars.bind_contextvars(request_id=request_id)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response
```

### 5.2 Phase 2: Metrics (Week 2-3)
```python
# Prometheus metrics endpoint
from prometheus_fastapi_instrumentator import Instrumentator
Instrumentator().instrument(app).expose(app, endpoint="/metrics")

# Key Metrics to Add:
# - http_requests_total{method, path, status}
# - http_request_duration_seconds{method, path}
# - db_query_duration_seconds{db, operation}
# - ai_tokens_total{provider, model, feature}
# - worker_runs_total{worker, status}
# - business_vouchers_posted_total{tenant}
# - gst_returns_filed_total{tenant, type}
# - alerts_generated_total{tenant, type}
# - morning_briefs_delivered_total{tenant, channel}
```

### 5.3 Phase 3: Tracing (Week 3-4)
```python
# OpenTelemetry setup
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.asyncpg import AsyncPGInstrumentor
from opentelemetry.instrumentation.pymongo import PyMongoInstrumentor

FastAPIInstrumentor.instrument_app(app)
AsyncPGInstrumentor().instrument()
PyMongoInstrumentor().instrument()

# Propagate trace context to AI calls
# Add span attributes for tenant_id, product, feature
```

### 5.4 Phase 4: Alerting (Week 4-5)
| Alert | Condition | Severity | Channel |
|-------|-----------|----------|---------|
| API Error Rate | > 5% 5xx over 5m | P1 | PagerDuty |
| API Latency P95 | > 2s over 5m | P2 | Slack |
| Worker Stuck | No heartbeat 10m | P2 | Slack |
| DB Connection Pool | > 90% used | P1 | PagerDuty |
| AI Error Rate | > 20% over 10m | P2 | Slack |
| Ledger Recon Mismatch | Any found | P2 | Slack |
| Morning Brief Failure | > 10% tenants failed | P2 | Slack |

---

## 6. Debugging Common Issues

### 6.1 "Tenant Not Found" / "Invalid App Key"
```bash
# Check tenant exists and module enabled
db.tenants.findOne({tenant_id: "xxx", "modules.business": true})
# Check app key in ALLOWED_APP_KEYS
grep ALLOWED_APP_KEYS config.py
```

### 6.2 "Ledger Post Failed — Account Not Found"
```bash
# Verify account code exists for tenant + entity
db.accounts.findOne({tenant_id: "xxx", accounting_entity_id: "yyy", code: "11010"})
# Check default account codes in service (temple/housing)
grep DEFAULT_BANK_ACCOUNT_CODES app/modules/temple/service.py
```

### 6.3 "Morning Brief Empty — No Snapshot Data"
```bash
# Check MitraBooks connector
# 1. Tenant has business module enabled
# 2. Accounting entity exists
# 3. Dashboard data available (get_business_dashboard)
# 4. Open items exist (allocation_service.list_open_items)
```

### 6.4 "Legal Alerts Not Generating"
```bash
# Check feature flags
LEGALMITRA_PROACTIVE_ENABLED=true
LEGALMITRA_MORNING_BRIEF_ENABLED=true
# Check practice data exists
db.legal_matters.find({tenant_id: "xxx", status: "active"})
# Check worker running
kubectl logs -l app=legal-sync-worker
```

---

## 7. Deployment & Release Operations

### 7.1 Current Deployment (Verified)
- **Frontend**: Vercel — `frontend/.vercel`, `.github/workflows/vercel-staging-deploy.yml`
- **Backend**: Render — `render.yaml`, `render-deploy.yml`, `render-staging-autodeploy.yml`
- **API proxy**: Vercel `/api/*` → Render
- **Database**: MongoDB + PostgreSQL (managed)
- **Migrations**: Alembic present — `alembic/`, `migrations/`, `alembic.ini`
- **Release**: semver tags (`backend-v1.3.0`), release preflight, tag-based rollback
- **CI**: 15 workflows — CI, CodeQL, Semgrep, Trivy, Playwright e2e, accounting stability gate, smoke tests

### 7.2 Required Deployment Runbooks
| Operation | Steps |
|-----------|-------|
| **Deploy API** | 1. Build Docker image 2. Run migrations (if any) 3. Deploy to staging 4. Smoke test `/ready` 5. Deploy to production (blue/green) |
| **Deploy Worker** | 1. Build image 2. Deploy (rolling update) 3. Verify startup logs 4. Check first run completion |
| **Schema Migration** | 1. Backup DB 2. Run migration script 3. Verify data integrity 4. Rollback plan |
| **Config Change** | 1. Update env vars 2. Restart pods (rolling) 3. Verify feature flag behavior |

---

## 8. Verification Status

- ✅ Health checks verified in `main.py:125-145`
- ✅ Worker startup/shutdown verified in `main.py:267-334`
- ✅ Claim-based scheduling verified in `worker.py`, `proactive_service.py`
- ✅ Audit logging verified in service layers
- ❌ Application-level metrics, tracing, structured logging — not found in `app/` (CI includes a daily ops check and smoke tests, but not app instrumentation)
- ❌ Alerting, dashboards — not found
- ❌ Product-specific runbooks — not documented in the audited repos
- ✅ Deployment verified: Render (backend) + Vercel (frontend), `/api` proxy, Alembic migrations
- ✅ CI verified: 15 workflows including CI, CodeQL, Semgrep, Trivy, Playwright e2e, release tag, Render/Vercel deploy