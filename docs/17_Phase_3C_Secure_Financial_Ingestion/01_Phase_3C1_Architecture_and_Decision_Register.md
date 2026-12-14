# Phase 3C.1 — Secure Ingestion Architecture & Decision Register

**Status:** Decision Gate — **STOP** before Phase 3C.2 implementation or dependency installation  
**Branch:** `phase3c/secure-financial-ingestion`  
**Database Revision:** `20261214_0008` (no new migrations, tables, or roles in 3C.1)  
**Date:** 14 December 2026

---

## 1. Security & Architecture Controls (Proposed)

1. **Auth & Authorization Boundary (Reused):**
   - Verified JWT + active session check precedes the single-statement PostgreSQL authorization snapshot via `Depends(require_entitled_agent("cfo_agent", allowed_roles=EXECUTION_ALLOWED_ROLES))` (`owner`, `admin`, `analyst`; `viewer` denied `403`).
   - `ingestion_engine_available` is reported **separately** from `cfo_execution_engine_available` (do not misrepresent CFO engine readiness).
2. **Defense-in-Depth `.xlsx` Pipeline (`C-04`):**
   - Streamed upload size check before buffering → magic bytes (`PK\x03\x04`) & extension check (`.xlsx` only; reject `.xlsm`, `.xls`, `.xlsb`, `.csv`, symlinks, encrypted OOXML).
   - `zipfile` pre-flight **before** opening workbook: reject path traversal (`..`, leading `/`, `\`), reject duplicate member names, enforce entry count cap, enforce max single member & total expanded size cap, enforce compression ratio cap (ZIP bomb protection), reject `vbaProject.bin` / macros, reject `externalLinks/` / OLE / embedded objects / activeX.
   - Safe XML scan via `defusedxml` on XML members (blocks XXE, DTD, entity expansion / billion laughs).
   - Formula policy: inspect `<f>` elements; reject external/DDE formulas; reject uncached formulas or read cached values only (see `CD-02`).
   - Always close workbook and delete temp files in `try/finally`. Wall-clock parse timeout.
3. **Persistence & Tenant Isolation:**
   - **No raw `.xlsx` files retained** in MVP after synchronous validation & normalization (avoids object-storage cost/residency complexity and minimizes breach blast radius; SHA-256 hash & metadata retained).
   - Normalized financial ingestion records (`financial_uploads`, `financial_snapshot_items`, `financial_validation_issues`) require a new forward migration (`20261214_0009_financial_ingestion.py`) with `FORCE RLS`, `workspace_id` ownership, least-privilege grants, `SECURITY DEFINER` write functions, and mandatory same-transaction `public.audit_events` persistence (`SQLSTATE 53300` rollback).
   - Exact error codes in API responses without leaking stack traces, internal paths, or customer financial payloads in logs.
   - **No external AI calls** anywhere in Phase 3C.

---

## 2. Founder Decision Register (`CD-01`–`CD-07`)

| ID | Topic | Proposed Default (Recommended) | Status |
|---|---|---|---|
| `CD-01` | **New dependencies for `.xlsx` parsing** | Approve **`openpyxl==3.1.5`** (MIT) + **`defusedxml==0.7.1`** (PSF-2.0) pinned with SHA-256 hashes in `backend/requirements.lock` (see §3 below). | **OPEN — Approval Required** |
| `CD-02` | **Accepted formats & hard resource limits** | `.xlsx` only; max upload **`5 MiB`**; max expanded size **`25 MiB`**; max ZIP entries **`100`**; max compression ratio **`100:1`**; max sheets **`10`**; max rows/sheet **`5,000`** (hard error, no silent truncation); max cols **`50`**; max cell length **`500`** chars; parse timeout **`10s`**. Reject macros (`.xlsm`/`vbaProject.bin`), external links, OLE, embedded objects. Reject formulas referencing external/DDE sources; allow simple local formulas only if cached value is present (`data_only=True`) or reject all formulas — **default: reject all formulas in MVP for maximum safety**. | **OPEN — Approval Required** |
| `CD-03` | **Raw file storage & retention** | **Do not persist raw `.xlsx` bytes** in MVP (in-memory / ephemeral temp file deleted immediately in `finally`). Store only `sha256`, filename metadata (sanitized), normalized records, lineage, and validation results in PostgreSQL. Avoids paid object storage & simplifies data residency/deletion. | **OPEN — Approval Required** |
| `CD-04` | **Currency & multi-currency policy** | **`INR` only** in MVP. Reject non-`INR` or mixed-currency workbooks with actionable error. Never net across currencies. | **OPEN — Approval Required** |
| `CD-05` | **Credit notes, advances & overpayments (`C-03`)** | **MVP Option A (Recommended):** Explicitly **reject** negative balances / credit notes / advances / overpayments with actionable row-level error (`UNSUPPORTED_NEGATIVE_BALANCE`), never silently discarding or netting them. **Option B:** Add explicit `entry_type` (`invoice` / `credit_note` / `advance`) and separate sub-totals. | **OPEN — Approval Required** |
| `CD-06` | **Data persistence schema (`20261214_0009`)** | Authorize one forward migration adding `financial_uploads`, `financial_snapshot_items`, and `financial_validation_issues` (all `FORCE RLS`, `workspace_id`, `SECURITY DEFINER` writes, mandatory audit events). Reuses existing `public.audit_events` & `agentcloud_app` / `agentcloud_security_definer` roles. | **OPEN — Approval Required** |
| `CD-07` | **Upload idempotency** | Key by `(workspace_id, sha256_hash)`. Re-uploading identical bytes in the same workspace returns `200` with existing upload summary and does not duplicate records or audit creation. Different bytes create a new versioned upload (`201`) without overwriting history. | **OPEN — Approval Required** |

---

## 3. Dependency Approval Proposal (`CD-01`) — NOT INSTALLED

Per repository policy (`AGENTS.md`), no dependency has been added or installed. Approval is requested for:

| Package | Proposed Pin | License | Purpose | Security Implications | Install Requirement |
|---|---|---|---|---|---|
| `openpyxl` | `3.1.5` (with `et-xmlfile` transitive) | MIT | Read `.xlsx` OOXML workbooks (`read_only=True, data_only=True`) and build downloadable template | Historically vulnerable to XML entity expansion if fed untrusted XML **without** pre-checks; mitigated by mandatory `zipfile` pre-flight caps + `defusedxml` pre-scan of every XML member before `load_workbook()`. Must run `pip-audit` after lock. | Add to `backend/requirements.txt`, compile hash-locked `backend/requirements.lock`, verify in local `.venv` & Linux CI. |
| `defusedxml` | `0.7.1` | PSF-2.0 | Safe XML parsing/scanning of OOXML archive members prior to `openpyxl` load (blocks XXE, DTD, entity expansion) | Zero transitive runtime dependencies; specifically hardened against XML bombs and external entity injection. Already transitively present in local venv via `pip-audit`, must be declared explicitly as a runtime pin. | Same as above. |

---

## 4. Stop Gate

Phase 3C.1 design artifacts are complete. **Implementation of Phase 3C.2 (migrations, parser, API routes) and dependency installation will begin only after Founder approval of `CD-01`–`CD-07`.**
