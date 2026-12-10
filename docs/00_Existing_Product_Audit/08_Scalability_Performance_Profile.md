# Scalability & Performance Profile

## SanMitra Technologies — System Capacity, Bottlenecks, and Scaling Characteristics

---

## 1. Current Architecture Scaling Model

### 1.1 Deployment Topology
```
                    ┌─────────────────┐
                    │   Load Balancer │  (Vercel/Cloudflare/ALB)
                    └────────┬────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
        ┌───────────┐  ┌───────────┐  ┌───────────┐
        │ API Pod 1 │  │ API Pod 2 │  │ API Pod N │  (Stateless FastAPI)
        └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
              │              │              │
              └──────────────┼──────────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
        ┌───────────┐  ┌───────────┐  ┌───────────┐
        │ MongoDB   │  │ PostgreSQL│  │ Redis     │  (Managed Services)
        │ (Atlas)   │  │ (RDS/     │  │ (ElastiCache)│
        │           │  │  CloudSQL)│  │           │
        └───────────┘  └───────────┘  └───────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
        ┌───────────┐  ┌───────────┐  ┌───────────┐
        │ Worker 1  │  │ Worker 2  │  │ Worker N  │  (Background Jobs)
        └───────────┘  └───────────┘  └───────────┘
```

### 1.2 Scaling Characteristics

| Component | Scaling Type | Current Constraint | Max Observed |
|-----------|--------------|-------------------|--------------|
| **API Pods** | Horizontal (stateless) | CPU/RAM per pod | 10+ pods (est.) |
| **MongoDB** | Vertical + Sharding | Connection pool, write throughput | 10k conn (Atlas M30+) |
| **PostgreSQL** | Vertical + Read Replicas | Write throughput, lock contention | 500 conn (RDS r6g.xlarge) |
| **Redis** | Horizontal (Cluster) | Memory, connections | 10 shards |
| **Workers** | Horizontal (claim-based) | Poll frequency, DB connections | 5+ per type |

---

## 2. Performance Baselines (Estimated from Code Analysis)

### 2.1 API Latency Targets (P95)

| Endpoint Category | Target | Basis |
|-------------------|--------|-------|
| **Simple CRUD** (parties, accounts) | < 200ms | Single PG query + Mongo write |
| **Dashboard / Aggregates** | < 500ms | Multiple PG aggregations (P&L, AR/AP) |
| **GST Return Assembly** | < 2s | Full period scan + JSON assembly |
| **Bank Recon Import** | < 5s (1k lines) | CSV parse + dedupe + suggestion engine |
| **GSTR-2B Reconciliation** | < 10s | 3-way match (portal × books × ITC) |
| **Financial Health** | < 1s | Pure compute over dashboard + aging |
| **Cash Flow Forecast** | < 1s | Pure compute over dashboard + aging |
| **Morning Brief Assembly** | < 1.5s | Snapshot + compliance calendar + AI (opt) |
| **Legal Hybrid Research** | < 15s | RAG + Tavily + Claude (sequential) |
| **Workflow Step Execution** | < 2s | Adapter logic + persistence |

### 2.2 Throughput Capacity

| Operation | Estimated Capacity | Bottleneck |
|-----------|-------------------|------------|
| **Journal Entries/sec** | 50-100 | PG write throughput, index updates |
| **Bank Statement Lines/sec** | 200-500 | CSV parse (CPU), dedupe (Mongo) |
| **GST Returns/day/tenant** | 10-20 | Assembly compute (CPU) |
| **Morning Briefs/day** | 1000+ (scheduled) | Worker poll + AI API latency |
| **Legal Alerts Refresh** | 50 tenants/min | Practice snapshot + evaluation |
| **Tally DayBook Ingestion** | 500 vouchers/min | HTTP + XML parse + PG writes |

---

## 3. Identified Bottlenecks

### 3.1 Database-Level

| Bottleneck | Location | Evidence | Mitigation |
|------------|----------|----------|------------|
| **PG Connection Pool Exhaustion** | Workers + API | `asyncpg` pool default 10-20; workers hold connections | Increase pool, use PgBouncer, reduce worker concurrency |
| **MongoDB Write Contention** | `audit_logs`, `bank_statement_lines` | High-volume append-only collections | Shard by `tenant_id`, batch writes |
| **Missing Indexes** | Legal alerts, workflow runs | Compound queries on `tenant_id + status + created_at` | Add compound indexes (observed in service `create_index` calls) |
| **PG Lock Contention** | Journal entry posting | `SELECT ... FOR UPDATE` on accounts for balance calc | Optimistic locking, batch posting |

### 3.2 Compute-Level

| Bottleneck | Location | Evidence | Mitigation |
|------------|----------|----------|------------|
| **GST Assembly Full Scan** | `gst_returns.py` | Iterates all invoices/bills for period | Materialized views, incremental assembly |
| **AR/AP Aging Recalculation** | `allocation_service`, `financial_health` | Recomputes from all allocations | Incremental aging, cached snapshots |
| **Synchronous AI Calls** | Morning Brief, Financial Health, Legal Research | Blocks request thread | Async/background, streaming, caching |
| **Worker Poll Overhead** | `worker.py`, `legal_sync_worker` | 60s poll interval, checks all tenants | Event-driven (Mongo change streams), exponential backoff |

### 3.3 Network/External

| Bottleneck | Location | Evidence | Mitigation |
|------------|----------|----------|------------|
| **Tally HTTP (LAN)** | `tally_http.py` | Single-threaded XML over HTTP, no connection pooling | Async client, batch requests |
| **Anthropic API Latency** | All AI narrations | 2-10s per call, sequential in some flows | Parallel calls, caching, fallback |
| **Tavily Search** | Legal Research | 5s timeout, sequential after RAG | Parallel RAG + Web, caching |
| **Razorpay Webhooks** | Payment processing | Must respond < 10s | Async processing, immediate ack |

---

## 4. Multi-Tenant Scaling Considerations

### 4.1 Tenant Isolation vs. Density

| Strategy | Pros | Cons | Current State |
|----------|------|------|---------------|
| **Shared DB, Row-Level Security** | Cost-efficient, simple | Noisy neighbor, blast radius | ✅ Current (both DBs) |
| **Per-Tenant Schema** | Isolation, custom indexes | Migration complexity, connection overhead | ❌ Not used |
| **Per-Tenant Database** | Full isolation, independent scaling | Cost, operational overhead | ❌ Not used |

### 4.2 Current Tenant Capacity Indicators

| Metric | Estimate | Limiting Factor |
|--------|----------|-----------------|
| **Tenants per API Pod** | 50-100 | Memory (tenant context cache), DB connections |
| **Tenants per MongoDB** | 1000+ | Index size, connection count |
| **Tenants per PostgreSQL** | 200-500 | Write throughput, vacuum, connection pool |
| **Worker Tenant Throughput** | 200 tenants/hour | Poll interval, claim locking |

### 4.3 Noisy Neighbor Scenarios

| Scenario | Impact | Mitigation |
|----------|--------|------------|
| Large tenant GST assembly | PG CPU spike, slows others | Per-tenant rate limits, background queue |
| Massive bank statement import | Mongo write spike, connection pool | Chunked import, priority queue |
| Legal research burst | Anthropic rate limits, latency | Tenant-level quotas, caching |
| Morning Brief all tenants at 8 AM | Worker thundering herd | Staggered scheduling, jitter |

---

## 5. SSDV Scaling Profile (Standalone)

| Aspect | Current | Limitation |
|--------|---------|------------|
| **Architecture** | Single-process, single-tenant | No horizontal scaling |
| **Database** | Local PostgreSQL | Vertical only |
| **Tally Ingestion** | Sequential HTTP | 1 company at a time |
| **MIS Snapshot** | Full recompute | O(n) on ledger size |
| **Streamlit UI** | Single user | No concurrent users |
| **Ask Engine** | Local Ollama | GPU memory bound |

**Migration Gap**: SSDV compute library extractable, but runtime requires:
- Multi-tenant data model
- Async/background job framework
- API layer with auth
- Horizontal worker scaling

---

## 6. Scaling Recommendations by Phase

### Phase 1: Immediate (0-3 months)
| Action | Target | Effort |
|--------|--------|--------|
| Add PgBouncer for PG connection pooling | 10x connection efficiency | Low |
| Enable MongoDB sharding on `tenant_id` | Horizontal write scale | Medium |
| Implement async AI calls with caching | 50% latency reduction | Medium |
| Add structured logging + correlation IDs | Debuggability | Low |
| Stagger Morning Brief scheduling | Eliminate 8 AM thundering herd | Low |

### Phase 2: Near-Term (3-6 months)
| Action | Target | Effort |
|--------|--------|--------|
| Read replicas for PG (dashboard queries) | Offload primary | Medium |
| Materialized views for GST/aging | Sub-second aggregates | High |
| Event-driven workers (Mongo change streams) | Eliminate polling | High |
| Per-tenant rate limiting + quotas | Noisy neighbor protection | Medium |
| OpenTelemetry + distributed tracing | Full observability | Medium |

### Phase 3: Strategic (6-12 months)
| Action | Target | Effort |
|--------|--------|--------|
| Extract `sanmitra-compute` library | Share SSDV/Unified logic | High |
| Per-tenant schema option (large tenants) | Isolation for enterprise | High |
| AI gateway (routing, caching, fallbacks) | Cost/latency control | High |
| Multi-region deployment (DR) | RPO/RTO compliance | Very High |
| SSDV → SaaS migration (AgentCloud) | Unified platform | Very High |

---

## 7. Capacity Planning Formulas

### 7.1 API Pod Sizing
```
pods = ceil(peak_rps * avg_latency_s / (cpu_cores_per_pod * 0.7 * requests_per_core_per_sec))
```
- `requests_per_core_per_sec` ≈ 100 (FastAPI + async PG)
- Target 70% CPU utilization

### 7.2 PostgreSQL Sizing
```
write_iops = journal_entries_per_sec * 3 (entry + lines + indexes)
read_iops = dashboard_rps * 5 (aggregations)
storage_gb = tenants * (100MB base + 10MB/month * months_active)
```

### 7.3 MongoDB Sizing
```
audit_log_gb_per_month = tenants * avg_mutations_per_day * 2KB * 30
bank_stmt_gb = tenants * statements_per_month * lines_per_stmt * 1KB
index_overhead = 1.5x data size
```

### 7.4 Worker Sizing
```
workers = ceil(tenants * jobs_per_tenant_per_day / (job_duration_s * 3600 * parallelism))
```
- Morning Brief: 1 job/tenant/day, 30s duration
- Legal Alerts: 1 job/tenant/day, 10s duration
- Ledger Recon: 1 job/tenant/day, 60s duration

---

## 8. Verification Status

- ✅ Scaling model inferred from stateless API + managed DB architecture
- ✅ Bottlenecks identified via code patterns (sync AI, polling workers, full scans)
- ✅ Multi-tenant density limits estimated from connection pool defaults
- ✅ SSDV scaling gap confirmed: single-tenant, single-process
- ✅ Capacity formulas derived from code inspection (not load testing)
- ⚠️ Actual performance baselines require load testing (not available)
- ⚠️ Current production metrics not accessible