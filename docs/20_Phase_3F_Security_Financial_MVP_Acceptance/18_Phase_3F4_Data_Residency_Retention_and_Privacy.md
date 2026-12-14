# Phase 3F.4.1 — Data Residency, Retention, Deletion & Privacy Plan

- **Status:** `proposed` (planning only — **no unverified legal compliance claims**)
- **Cross-References:** `IS-05`, `OPS-03`, `OPS-04`
- **Disclaimer:** This document is an engineering and operational planning note, **not** legal advice. Review applicable obligations under India's **Digital Personal Data Protection Act, 2023 (DPDP Act)** and Rules with qualified legal counsel prior to commercial launch.

---

## 1. Data Inventory & Processing Locations

| Data Category | Examples | Storage / Processing Location | Contains Financial / PII? |
|---|---|---|---|
| **Customer Identity & Auth** | Email, full name, Supabase `sub`, verification status, session metadata | Supabase Auth (**`ap-south-1` Mumbai** recommended) + PostgreSQL `users` / `auth_sessions` | **Yes (PII)** |
| **Workspace & Entitlements** | Company/workspace name, slug, member roles, CFO entitlement status | PostgreSQL (`ap-south-1` recommended) | Low (Business metadata) |
| **Raw Uploaded `.xlsx` Workbooks** | Original Excel bytes submitted by customer | Processed **in-memory / ephemeral isolated worker**; **NOT retained** after validation (`raw_file_retained: false`) | Ephemeral only |
| **Normalized Financial Snapshots** | Cash, income/expense FYTD, GST payable, AR/AP party names, invoice refs, amounts, due dates | PostgreSQL (`financial_uploads`, `financial_snapshot_items`, `financial_validation_issues`) | **Yes (Confidential Financial Data)** |
| **Audit Events** | Actor UUID, action code, timestamp, metadata JSON (no amounts/PII payloads) | PostgreSQL `audit_events` | Pseudonymous metadata |
| **Transactional Emails** | Email address, verification/reset links (never financial figures) | SMTP provider (e.g., Resend — confirm region/DPA before pilot; note US/EU processing possible) | **Yes (Email PII)** |
| **Backups** | Encrypted PostgreSQL physical/WAL snapshots & logical dumps | Primary region (`ap-south-1`) + Founder-approved encrypted off-host storage | **Yes (Confidential Financial Data)** |
| **Monitoring & Logs** | Route template, HTTP status, exception class name, latency | Safe JSON logs (`SafeErrorMiddleware`); **zero** request bodies, JWTs, or financial figures | **No** (by design) |

### Key Cross-Border Processing Note
- Hosting **Supabase + PostgreSQL + FastAPI** in **Mumbai (`ap-south-1`)** keeps core financial data and primary identity records in India.
- Email providers (e.g., Resend/Brevo) and global CDN/frontend hosts may route metadata outside India; disclose this accurately in the customer privacy notice and verify vendor DPAs before external pilot.

---

## 2. Retention & Deletion Policy Options (Founder Decision Required)

> **Important distinction:** SanMitra AgentCloud stores **analytical financial snapshots** derived from customer-uploaded Excel exports — it is **not** the customer's statutory book of accounts or ERP system of record. Do **not** automatically impose a 7-year statutory accounting retention period on analytical snapshots unless a specific commercial or legal obligation requires it.

| Data Class | Option A — Lean MVP (Recommended) | Option B — Extended Operational | Option C — Customer-Configurable |
|---|---|---|---|
| **Accepted Financial Snapshots** | Retain while workspace is active; purge within **30 days** of verified workspace deletion request (or export + delete) | Retain **12–24 months** rolling for trend comparison, then purge | Customer chooses 90d / 12m / 24m (post-MVP) |
| **Rejected Uploads & Validation Issues** | Retain metadata/issues **30–90 days** for support debugging, then purge | Retain **180 days** | Configurable |
| **Audit Events (`audit_events`)** | Retain **12 months** active (pseudonymous UUIDs, zero financial payloads); anonymize/purge user email link on account closure | Retain **24 months** | Legal hold override where required |
| **Customer Account Closure** | Immediate session revocation (`auth_sessions`); soft-suspend immediately, hard-delete PII within **30 days** (preserving non-PII workspace integrity if other owners remain) | 14-day grace + hard delete | Self-serve export + delete |
| **Workspace Deletion** | Owner-initiated + confirmation; soft-archive immediately, hard purge DB rows within **30 days** | 30-day cooling-off + hard purge | With legal-hold pause |
| **Backups Expiration** | Deleted records expire naturally with backup rotation (**7d** Supabase Pro daily; **30d** max off-host encrypted archive) | 30–90 day rotation | Custom enterprise SLA |
| **Customer Data Export** | Pre-deletion Markdown Brief export (already implemented); add JSON/CSV snapshot export prior to commercial launch | Same + signed export bundle | Scheduled export |

---

## 3. Pre-Pilot Confidentiality & Privacy Checklist

- [ ] Publish clear **Terms of Service & Privacy Notice** stating AgentCloud is an analytical CFO assistant (not statutory accounting, tax, or audit advice — aligned with `RI-MVP-01`).
- [ ] Disclose memory-only browser policy and explicitly warn that copied/downloaded/printed exports leave AgentCloud's boundary (already shown in UI).
- [ ] Define **grievance / support contact** email and breach-notification procedure (align timelines with legal counsel review of DPDP Act, 2023).
- [ ] Execute vendor DPAs for hosting, DB/Auth, SMTP, and monitoring providers before ingesting any real customer financial data.


---

## `OP-R04` Complete Data Processing Path Addendum (14 December 2026)

- **Storage residency ≠ Processing residency:** Supabase `ap-south-1` (Mumbai) covers database & Auth storage, **not** backend compute when FastAPI runs outside India.
- **Render `singapore` path:** Customer Browser (India) → Static CDN (Global) → FastAPI Backend (**Singapore**) → Supabase Auth & PostgreSQL (**Mumbai, India**). Temporary in-memory XLSX parsing & JSON report generation occur in Singapore.
- **Hostinger India KVM Mumbai path:** Customer Browser (India) → Static CDN (Global) → FastAPI Backend (**Mumbai, India**) → Supabase Auth & PostgreSQL (**Mumbai, India**).
- **Subprocessors to disclose in privacy notice:** Frontend CDN, FastAPI host, Supabase (AWS `ap-south-1`), SMTP provider (e.g., Resend — confirm region/DPA), and monitoring/support access.
- **DPDP disclaimer:** This mapping is an engineering inventory only, not a legal compliance determination.
