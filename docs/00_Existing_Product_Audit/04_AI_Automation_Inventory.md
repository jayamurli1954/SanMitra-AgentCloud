# AI & Automation Inventory

## SanMitra Technologies — AI/ML Models, Agents, and Automated Workflows

---

## 1. AI Model Registry

| Model ID | Provider | Model Name | Purpose | Products | Config Location | Status |
|----------|----------|------------|---------|----------|-----------------|--------|
| **CLAUDE-LEGAL** | Anthropic | `claude-3-5-sonnet-latest` | Legal counsel, hybrid research, matter briefs | LegalMitra | `config.py:194-195` (`CLAUDE_LEGAL_COUNSEL_MODEL`) | Production |
| **CLAUDE-HEALTH** | Anthropic | `claude-haiku-4-5` | Financial Health narration | MitraBooks | `config.py:262` (`FINANCIAL_HEALTH_AI_MODEL`) | Production |
| **CLAUDE-CASH** | Anthropic | `claude-haiku-4-5` | Cash Flow Forecast narration | MitraBooks | `config.py:270` (`CASH_FLOW_AI_MODEL`) | Production |
| **CLAUDE-AGENTS** | Anthropic | `claude-haiku-4-5` | OfficeMitra agents narration | OfficeMitra | `config.py:277` (`AGENTS_AI_MODEL`) | Production |
| **CLAUDE-OFFICE** | Anthropic | `claude-haiku-4-5` | OfficeMitra AI orchestration | OfficeMitra | `config.py:283` (`OFFICEMITRA_AI_MODEL`) | Production |
| **GEMINI-EMBED** | Google | `gemini-embedding-001` | RAG embeddings (fallback) | LegalMitra, OfficeMitra | `config.py:178` (`RAG_GEMINI_EMBED_MODEL`) | Production |
| **GEMINI-FALLBACK** | Google | `gemini-2.5-flash` | Legal fallback (uncited) | LegalMitra | `config.py:197` (`LEGAL_FALLBACK_GEMINI_MODEL`) | Production (flagged off) |
| **OLLAMA-LLM** | Local (Ollama) | Configurable (e.g., `llama3`) | SSDV Ask Engine (NLQ) | SSDV | `SSDV/src/ssdv/ask/__init__.py` | Production (standalone) |
| **HASH-EMBED** | Local | Deterministic hash (256-dim) | RAG embeddings (default, no API) | LegalMitra, OfficeMitra | `config.py:172-174` (`RAG_EMBEDDING_PROVIDER=hash`) | Production |
| **OPENAI-EMBED** | OpenAI-compatible | `text-embedding-3-small` | RAG embeddings (gateway) | LegalMitra, OfficeMitra | `config.py:315-317` (`RAG_EMBEDDING_OPENAI_*`) | Configurable |

---

## 2. AI Feature Flags (config.py)

| Flag | Default | Controls | Products |
|------|---------|----------|----------|
| `FINANCIAL_HEALTH_AI_ENABLED` | `true` | CFO-Insight AI narration | MitraBooks |
| `CASH_FLOW_AI_ENABLED` | `true` | Cash Forecast AI narration | MitraBooks |
| `AGENTS_AI_ENABLED` | `true` | Morning Brief AI narration | OfficeMitra |
| `OFFICEMITRA_AI_ENABLED` | `true` | OfficeMitra AI orchestration | OfficeMitra |
| `CLAUDE_LEGAL_COUNSEL_ENABLED` | `true` | Legal hybrid research | LegalMitra |
| `LEGAL_HYBRID_AI_FALLBACK_ENABLED` | `false` | Uncited Gemini fallback | LegalMitra |
| `LEGAL_RAG_ENABLED` | `true` | Local RAG lookup | LegalMitra |
| `LEGALMITRA_PROACTIVE_ENABLED` | `true` (dev) / `false` (prod) | Stage 4 alerts + brief | LegalMitra |
| `LEGALMITRA_AGENTIC_ENABLED` | `false` (prod) / `true` (dev) | Stage 5 guided workflows | LegalMitra |
| `AGENTS_WORKER_ENABLED` | `true` | OfficeMitra scheduler | OfficeMitra |
| `RAG_AUTO_SYNC_ENABLED` | `true` | Auto-sync low-confidence queries | LegalMitra |
| `LEGAL_SYNC_WORKER_ENABLED` | `true` | RAG ingestion worker | LegalMitra |

---

## 3. AI-Enhanced Capabilities (Deterministic Compute + AI Narration)

### 3.1 MitraBooks — Financial Health (CFO-Insight)
**File**: `app/modules/business/financial_health.py`
- **Compute**: `assemble_financial_health()` — pure function, 12 KPIs, 5 charts, 8 alerts
- **Narration**: `narrate_financial_health()` (lines ~300+) — calls Anthropic Claude
- **Guardrail**: "Every figure is computed deterministically from the posted ledger; the model only rewrites prose, never introduces a number" (config.py:258-260)
- **Fallback**: Deterministic summary when AI disabled/fails
- **Token Limit**: 400 tokens (config.py:263)

### 3.2 MitraBooks — Cash Flow Forecast
**File**: `app/modules/business/cash_flow_forecast.py`
- **Compute**: `assemble_cash_flow_forecast()` — pure function, 6-month projection, runway, burn rate
- **Narration**: `narrate_cash_flow_forecast()` — calls Anthropic Claude
- **Guardrail**: Same as Financial Health (config.py:265-271)
- **Token Limit**: 400 tokens (config.py:271)

### 3.3 OfficeMitra — Morning Brief Agent
**File**: `app/modules/office_ai/agents/morning_brief.py`
- **Compute**: `assemble_morning_brief()` — pure function over canonical Business Snapshot
- **Narration**: `narrate_morning_brief()` (lines ~185+) — calls Anthropic Claude
- **Privacy Guardrail**: "AI note receives aggregates and deadline titles only — no party names, bill numbers or contact details leave the platform" (lines 8-11)
- **Token Limit**: 300 tokens (config.py:278)

### 3.4 LegalMitra — Matter Intelligence Brief
**File**: `app/modules/legal/practice_service.py`
- **Compute**: `generate_matter_brief()` — grounded in matter documents/timeline
- **Narration**: Uses hybrid research (RAG + Tavily + Claude)
- **Advisory Notice**: "Not final legal advice. Qualified professional must review" (line 39-43)

---

## 4. AI-Native Capabilities (LLM as Primary Execution)

### 4.1 LegalMitra — Hybrid Legal Research (Stage 2)
**File**: `app/modules/legal_compat/service.py` → `build_hybrid_legal_response()`
- **Pipeline**: RAG (local corpus) → Tavily Web Search → Claude Synthesis
- **Contract**: Returns citations only; refuses uncited generation unless authorized offline slice matches
- **Fallback**: `LEGAL_HYBRID_AI_FALLBACK_ENABLED` controls uncited Gemini responses (default OFF)
- **Citation Enforcement**: Workflow adapter refuses research without jurisdiction (workflow_adapters.py:125-145)

### 4.2 SSDV — Ask Engine (Natural Language Queries)
**File**: `SSDV/src/ssdv/ask/__init__.py` → `ask_books()`
- **Model**: Ollama local LLM (configurable)
- **Context**: MIS Snapshot + ledger data
- **Use Case**: "What is my cash runway?", "Show me overdue receivables"
- **Standalone**: No API cost, runs locally

### 4.3 OfficeMitra — Ask (Future/Planned)
**File**: `app/modules/office_ai/agents/` (referenced in runtime)
- **Planned**: Software-agnostic NLQ over canonical Business Snapshot
- **Would reuse**: Same adapter pattern as Morning Brief

---

## 5. Automated Workflows (Deterministic, Non-AI)

### 5.1 Background Workers (app/main.py)

| Worker | Schedule | Trigger | Key Operations |
|--------|----------|---------|----------------|
| **Legal Sync Worker** | Continuous (poll 60s) | Queue-based | RAG document ingestion from official sources, embedding generation |
| **Seva Reminder Worker** | Daily | Cron-like | MandirMitra seva payment reminders via WhatsApp/Email |
| **Ledger Reconciliation** | Configurable (24h default) | Interval | MongoDB↔PostgreSQL ledger consistency check, lookback 3 days |
| **OfficeMitra Agents Worker** | Poll-based (configurable) | Claim + time | Runs Morning Brief, Compliance Calendar per tenant config |

### 5.2 LegalMitra Proactive Alerts (Stage 4)
**File**: `app/modules/legal/proactive_service.py`
- **Trigger**: Manual API call (`refresh_practice_alerts`) or scheduled
- **Evaluation**: Pure function `_candidate_alerts()` over practice snapshot
- **Alert Types**:
  1. `hearing_approaching` — within 7 days (configurable)
  2. `deadline_approaching` — within 7 days
  3. `compliance_gap_missing_documents` — active matter, 0 docs
  4. `matter_awaiting_review` — draft/pending > 7 days
  5. `dormant_matter` — no activity > 45 days
- **Deduplication**: `dedupe_key` prevents duplicate alerts
- **Lifecycle**: Open → Snoozed → Resolved/Dismissed (auto + manual)

### 5.3 Bank Reconciliation Suggestion Engine
**File**: `app/modules/business/bank_recon.py`
- **Trigger**: Manual (CSV upload → suggest matches)
- **Logic**: Exact amount match + 7-day date window (`SUGGEST_DATE_WINDOW_DAYS = 7`)
- **Never Auto-Applies**: Maker-checker — accountant confirms each match
- **Metadata Only**: Matches stored in MongoDB, never post to GL

### 5.4 GST Return Assembly
**File**: `app/modules/business/gst_returns.py`
- **Trigger**: Manual API call per period
- **Compute**: Pure assembler `assemble_gstr3b()` + async gatherer `build_gstr3b()`
- **Returns**: GSTR-3B, GSTR-1, CMP-08, GSTR-4, GSTR-2B Reconciliation
- **Source**: Immutable PostgreSQL ledger (tax heads) + posted invoice documents

### 5.5 SSDV Automated Banking
**File**: `SSDV/src/ssdv/banking/generate.py` → `generate_banking()`
- **Trigger**: Scheduled (month-end)
- **Operations**: Bank charges, EMI posting, OD interest calculation
- **Calendar Aware**: Uses holiday calendar, working day adjustments

### 5.6 Tally Ingestion (SSDV)
**File**: `SSDV/src/ssdv/ingest/tally_daybook.py`
- **Trigger**: Manual/Scheduled
- **Process**: HTTP XML request to Tally (port 9000) → parse DayBook → post vouchers
- **Idempotency**: Voucher-level deduplication

---

## 6. RAG / Embeddings Pipeline

### 6.1 Embedding Providers (config.py:171-181, 314-317)
```python
RAG_EMBEDDING_PROVIDER = "hash"        # Default: deterministic, no API
RAG_EMBEDDING_HASH_DIM = 256
RAG_EMBEDDING_ST_MODEL = "all-MiniLM-L6-v2"  # SentenceTransformers (unused if hash)
RAG_GEMINI_EMBED_MODEL = "gemini-embedding-001"
RAG_GEMINI_EMBED_DIM = 768
RAG_EMBEDDING_OPENAI_URL = ""          # OpenAI-compatible gateway
RAG_EMBEDDING_OPENAI_MODEL = "text-embedding-3-small"
```

### 6.2 RAG Collections (MongoDB)
- `rag_documents` — Source documents (acts, rules, judgements)
- `rag_chunks` — Text chunks with embeddings
- `rag_extracts` — Extracted matter documents (legal)
- Indexes: Vector search (if provider supports) or text search fallback

### 6.3 LegalMitra RAG Flow
1. Document ingested → chunked → embedded → stored
2. Query → embed → vector search → top-K chunks
3. Chunks + query → Claude (hybrid research) → cited response
4. Low-confidence → auto-sync queue → re-ingest from official source

---

## 7. AI Cost Monitoring (config.py:286-287)

```python
OFFICEMITRA_AI_COST_PER_1M_INPUT = "0.80"   # USD heuristic
OFFICEMITRA_AI_COST_PER_1M_OUTPUT = "4.00"  # USD heuristic
```
- **Purpose**: Monitoring only, not billing
- **Tracked**: Per-tenant, per-agent approximate token usage
- **Retention**: `OFFICEMITRA_RETENTION_DAYS = 90` (config.py:289)

---

## 8. Deterministic Guardrails Summary

| Capability | Guardrail | Enforcement |
|------------|-----------|-------------|
| Financial Health | AI never invents numbers | Pure compute function; narration receives only aggregates |
| Cash Flow Forecast | AI never invents numbers | Pure compute function; narration receives only projections |
| Morning Brief | AI never sees PII | Aggregates + deadline titles only to AI |
| Legal Research | Never invents citations | Refuses without jurisdiction; hybrid requires citations |
| Workflow Adapters | Human gates on research/draft | `requires_human_gate: true` on RESEARCH, DRAFT, REVIEW |
| Bank Recon | Never auto-posts | Matches = metadata only; maker-checker confirmation |

---

## 9. Verification Status

- ✅ All AI models identified via `config.py` and source inspection
- ✅ Feature flags mapped with environment-specific defaults
- ✅ AI-Enhanced capabilities verified: compute/narration separation
- ✅ AI-Native capabilities verified: Legal Research, SSDV Ask
- ✅ Automated workflows verified: 6 background workers + proactive alerts
- ✅ RAG pipeline verified: providers, collections, flow
- ✅ Guardrails verified in code comments and config documentation
- ✅ Cost monitoring heuristics confirmed