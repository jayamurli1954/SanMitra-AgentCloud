# Phase 3D.1 — Architecture & Founder Decision Register

**Status:** Decision Gate — **STOP** before Phase 3D.2 implementation  
**Branch:** `phase3d/cfo-intelligence-business-brief`  
**Database Revision:** `20261214_0009` (no new migration proposed in default Option A)  
**Date:** 14 December 2026

---

## 1. Security & Architecture Principles

- **Reuse existing platform foundation:** JWT + active-session auth → `require_entitled_agent("cfo_agent", allowed_roles=...)` → `agentcloud_app` with `FORCE RLS` (`is_active_entitled_cfo_reader`).
- **Role permissions:** `owner`/`admin`/`analyst` may generate/view CFO intelligence & Business Brief; `viewer` may **read** generated/on-demand briefs (`REPORT_VIEW_ALLOWED_ROLES`) once enabled — wait, let's make execution vs read explicit under `ID-01`.
- **Untrusted workbook strings:** Treat `company_name`, `party`, and `bill_no` strictly as untrusted data (never interpolated into SQL, HTML unescaped, or LLM prompts).
- **Zero external AI / Zero paid services:** Phase 3D computes 100% deterministically in pure Python (`Decimal`). Optional LLM narrative polishing is deferred behind separate privacy/provider approval.
- **No new dependencies:** Zero changes to `requirements.txt` / `requirements.lock` required.

---

## 2. Proposed API Endpoints (Subject to `ID-01`–`ID-08`)

Prefix: `/api/v1/workspaces/{workspace_id}/cfo`
1. `GET /uploads/{upload_id}/intelligence` — deterministic CFO intelligence JSON for an accepted, `report_eligible=true` upload (optional `?as_of_eval_date=YYYY-MM-DD` defaulting to UTC today for staleness check only; aging strictly uses `upload.as_of_date`).
2. `GET /uploads/{upload_id}/business-brief` — structured JSON + clean UTF-8 plain-text Business Brief (`C-05` verified, zero mojibake).

*Note:* `cfo_execution_engine_available` transitions from `false` to `true` only once Phase 3D.3 acceptance closes.

---

## 3. Founder Decision Register (`ID-01`–`ID-08`)

| ID | Topic | Recommended Default | Status |
|---|---|---|---|
| `ID-01` | **Persistence vs on-demand calculation** | **Option A (Recommended):** Compute deterministically **on-demand** from immutable `financial_uploads` + `financial_snapshot_items` (zero new migration, zero new DB tables, zero risk of stale cached outputs). Emit read/generate audit events? Only log safely without financial payloads (`ID-07`). | **OPEN** |
| `ID-02` | **Aging bucket boundaries** | Confirmed overdue only (`due_date < as_of_date`): **`1–30`, `31–60`, `61–90`, `90+` days**. Due today (`due_date == as_of_date`) kept in separate `due_today` bucket; future in `not_yet_due`; blank in `due_date_unknown` (`C-01`). | **OPEN** |
| `ID-03` | **Upcoming obligation/collection horizons** | **`7`, `14`, and `30` days** after `as_of_date` (inclusive). | **OPEN** |
| `ID-04` | **Risk thresholds** | Adopt table in `00_Phase_3D1_...md §3.5` (overdue AR/AP ≥25% medium / ≥40% high; top-1 concentration ≥30% medium / ≥50% high; 7d funding gap >0 high; unknown due dates ≥10% medium / <10% low; staleness >7d medium / >30d high). | **OPEN** |
| `ID-05` | **Business Brief output formats** | Structured **JSON** + clean UTF-8 **Markdown/plain text** (`C-05`). PDF/HTML/WhatsApp rendering deferred to Phase 3E. | **OPEN** |
| `ID-06` | **Deterministic vs optional LLM narrative** | **100% deterministic in Phase 3D** (no external AI calls, ₹0 cost, zero hallucination risk). Optional LLM prose layer deferred until separate privacy/provider approval. | **OPEN** |
| `ID-07` | **Audit events for on-demand generation** | No new `audit_events` writes needed on read-only `GET` (reuses `FORCE RLS` + `is_active_entitled_cfo_reader`). If `ID-01` switches to persisted reports, require mandatory `SECURITY DEFINER` + same-transaction `audit_events`. | **OPEN** |
| `ID-08` | **Evaluation reference date for staleness** | Default to current UTC date (`date.today()`), allow explicit override query param for deterministic testing; **aging always uses workbook `as_of_date`**. | **OPEN** |

---

## 4. Stop Gate

Phase 3D.1 design deliverables are complete. **Phase 3D.2 implementation will begin only after Founder approval of `ID-01`–`ID-08`.**
