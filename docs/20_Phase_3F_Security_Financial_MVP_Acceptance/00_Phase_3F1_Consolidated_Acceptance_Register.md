# Phase 3F.1 — Consolidated Acceptance Register

**Branch:** `phase3f/security-financial-mvp-acceptance`  
**Base (`main`):** `64e60faba9a6265726b8f6c18e41b3f7f63e5519` (PR #30, Phase 3E merged)  
**Database Revision:** `20261214_0009` (`9` `FORCE RLS` tables)  
**Status:** **Phase 3F.1 planning only** — no Phase 3F.2 code, migrations, dependencies, or deployment authorized.

> No gate below may be silently removed, downgraded, or marked closed without primary execution evidence.

## Master Open Gate Inventory

| Gate | Origin | Original Requirement | Current Implementation / Evidence | Missing Evidence / Required Action | Blocks | Approval Needed? |
|---|---|---|---|---|---|---|
| **FE-P01** | Phase 3E | Bounded periodic authz revalidation (**approved FD-3F-04: 60s** while financial reports visible & tab active), plus checks on tab focus/visibility, report nav, workspace switch, export & auth lifecycle; immediate cleanup on revocation; network-interruption safety; export revalidation; max detection interval documented. **Included in Phase 3F.2 exit criteria.** | `15s` cooldown on focus/nav only (`App.tsx`) | Implement 60s periodic timer, `visibilitychange`, overlapping-request prevention, fail-closed concealment on prolonged unverifiable auth, tests & docs | Synthetic MVP / Pilot / Launch | No (Phase 3F.2D) |
| **FE-P02** | Phase 3E | Complete runtime validation of all nested financial structures, lineage equality, requested vs returned `upload_id`, post-revalidation export context | Partial validators in `frontend/src/lib/validators.ts` | Validate aging buckets, concentration, risks, actions, horizons, outer vs nested Brief lineage, upload ID match, fail-closed tests | Pilot & Launch | No (Phase 3F.2) |
| **FE-P03** | Phase 3E | Complete browser matrix: rejected/duplicate/oversized uploads, workspace switch during upload, logout during requests, revocation, viewer restrictions, Copy/MD/Print, `360/768/1024/1440px`, a11y, prod dev-token lockout | 1 happy-path real-browser journey at `1440×900` + 6 screenshots + `8/8` Node tests | Execute full negative/concurrency/export/responsive/a11y matrix & prod-build auth-gate verification | Synthetic MVP / Pilot / Launch | Only if installing Playwright |
| **FE-R07 / FE-R08** | Phase 3E.1 | Automated browser E2E security regression & multi-viewport visual evidence | Deferred from Phase 3E | Covered by `FE-P03` | Pilot & Launch | Only if new test dep |
| **DI-P01** | Phase 3D | Unified final authorization snapshot (single DB statement), mandatory server-derived `session_ref`, deterministic revocation-race tests | Separate SQL checks; optional `session_ref` param in internal service | Make `session_ref` mandatory, unify final authz check in 1 SQL query, add deterministic race tests | Pilot & Launch | No (Phase 3F.2) |
| **DI-P02** | Phase 3D | Extreme-value Decimal, risk-threshold boundary, multi-snapshot & remaining financial traceability tests | Partial coverage in `test_cfo_intelligence_3d.py` | Add max Decimal, exact boundary ratios, multi-snapshot isolation assertions | Pilot & Launch | No (Phase 3F.2) |
| **DI-P03** | Phase 3D | Browser E2E safety verification for CFO intelligence & Business Brief | Preserved pending `FE-P03` | Close only after `FE-P03` completes | Pilot & Launch | No (Phase 3F.3) |
| **FI-P01** | Phase 3C | Hard parser termination / process-level timeout, concurrent ingestion limits & cancellation cleanup | Cooperative limits & streaming `5 MiB` body cap only | Add isolated worker/subprocess timeout + concurrency cap + cleanup proof | Pilot & Launch | No (Phase 3F.2) |
| **FI-P02** | Phase 3C | Full original residual requirements: (1) exact affected PG security catalogue restoration across `0008 → 0009 → 0008 → 0009`; (2) refused downgrade with accepted financial data & unchanged DB state; (3) membership & entitlement revocation during workbook parsing; (4) account suspension & workspace archival during parsing; (5) session & entitlement expiry during long-running requests; (6) financial read permissions for all roles & revoked states; (7) audit failure rollback across all 3 financial ingestion tables; (8) direct DB malformed payload, nonfinite monetary value, date, precision & reconciliation invariant tests. Preserves trusted parser/runtime credential boundary. | Partial roundtrip & unit tests in `3C` | Complete full catalogue equality + refused downgrade + all concurrency/revocation/direct-DB invariant tests in Phase 3F.2A | Pilot & Launch | No (Phase 3F.2A) |
| **FI-P03 / C-06** | Phase 3C / 2 | Distinguish synthetic PoC validation from production financial validation. **Representative financial correctness validation is required BEFORE any pilot involving actual customer financial data** (not deferred until commercial launch). | Synthetic PoC fixtures only | Prepare independently hand-calculated synthetic validation pack (`FD-3F-03`) in Phase 3F.2C; actual customer-pilot validation remains required before live customer data | **Pilot (real data)** & Commercial Launch | Yes (Founder dataset before live customer data) |
| **RI-MVP-01** | Phase 3F.1 | Unsupported legal & tax inference prevention (arising from *Delmos Aviation* review) | Deterministic engine avoids write-offs/tax calc; not yet explicitly asserted across all outputs | Add explicit automated assertions verifying reports never treat overdue payables as extinguished/taxable income, never recommend write-offs, distinguish reported vs calculated values | Synthetic MVP / Pilot / Launch | No (Phase 3F.2) |
| **PI-R01** | Phase 3B.6 | Both serialization orders for concurrent grant/revoke + membership/entitlement changes during authz | One order tested | Add reverse-order deterministic lock tests | Pilot & Launch | No (Phase 3F.2) |
| **PI-R02** | Phase 3B.6 | Include operator function `EXECUTE` privileges in migration catalogue snapshot | Omitted from 3B.6 snapshot | Include `agentcloud_entitlement_ops` `EXECUTE` ACLs in exact catalogue equality test | Pilot & Launch | No (Phase 3F.2) |
| **WD-07** | Phase 3B.3 | In-app membership acceptance/consent before open public registration | Pilot uses out-of-band consent | Required before open registration (documented pilot limitation) | Commercial Launch | Yes (UX/product) |
| **WD-08** | Phase 3B.3 | Orphaned workspace recovery SOP (fail-closed, no auto-promotion) | Single-owner invariant enforced | Document audited founder support recovery runbook | Pilot & Launch | Yes (Ops SOP) |
| **WR-B03** | Phase 3B.3 | **Security boundary:** custom PostgreSQL GUC-based identity is **NOT tamper-proof** against compromised runtime DB credentials or arbitrary SQL execution. Verify app-controlled transaction-local identity, absence of HTTP identity overrides, least privilege, and no unsafe SQL execution paths. Do not claim RLS alone protects against a compromised trusted app principal. | Documented & enforced via `set_transaction_tenant_context` | Re-verify HTTP override rejection & document explicit trust boundary in Phase 3F.2 | Pilot & Launch | No (Phase 3F.2A) |
| **WR-D01** | Phase 3B.3 | Exhaustive reverse-order concurrency & audit assertions across revocation, archival, suspension | Partial deterministic races in `3B.3C` | Complete remaining race orders & audit assertions | Pilot & Launch | No (Phase 3F.2A) |
| **WR-D02** | Phase 3B.3 | Full ASGI request-disconnect cancellation testing | DB `pg_cancel_backend()` `57014` tested | Add ASGI client-disconnect cancellation test & document pre- vs post-commit semantics | Pilot & Launch | No (Phase 3F.2B) |
| **ED-F01** | Phase 3B.4 | Authenticated DB principal (`session_user`) is **already recorded** alongside the declared `--operator` label in Phase 3B.4. Remaining gate: **individually authenticated and attributable human operator identity** before multi-operator use. Single-founder-controlled credential remains approved for pilot. | `session_user` logged in `audit_events` | Preserve single-operator pilot restriction; require individual operator credentials before multi-operator expansion | Multi-operator / Commercial Launch | Yes (Multi-operator) |
| **IS-03** | Phase 3B.0/2D | Session lifecycle, revocation tombstones & live provider session revocation/refresh enforcement | Local tombstones verified with `LocalTestAuthProvider` | Verify against live Supabase Auth in Phase 3F.4 | Pilot & Launch | Yes (Supabase account) |
| **IS-04** | Phase 3B.0 | Production server-derived identity enforcement & data residency controls | Local env guards tested | Confirm region-locked production hosting & live issuer/JWKS lock in Phase 3F.4 | Pilot & Launch | Yes (Infra/Founder) |
| **IS-05** | Phase 3B.0 | Safe telemetry, structured logging & zero financial/PII payload leakage | Local redaction tests pass | Confirm production monitoring/telemetry configuration in Phase 3F.4 | Pilot & Launch | Yes (Infra/Founder) |
| **SR-07** | Phase 3B.2C | **Business-route security acceptance** across financial ingestion, CFO intelligence, Business Brief, and all workspace-scoped endpoints (not just identity sync) | Individual route tests exist | Consolidate cross-route authz/identity/isolation acceptance evidence in Phase 3F.2A & verify with live Supabase in 3F.4 | Pilot & Launch | Yes (Live Supabase in 3F.4) |
| **OPS-01–OPS-07** | Phase 3F.4 | Live Supabase Auth, SMTP/email verification, secrets mgmt, data residency, retention & deletion policy, backup/restore, monitoring, deployment/rollback, incident response | Not provisioned (₹0 spend rule) | Plan & obtain Founder approval before any paid account/hosting | Pilot & Launch | **Yes (Founder + Spend)** |

## Phase 3F.2 Conditional Closure Residual Gates (`SF-P01`–`SF-P04`)

| Gate | Cross-Ref | Remaining Requirement | Blocks |
|---|---|---|---|
| **SF-P01** | `SF-F01`, `SF-F02`, `SF-F03`, `FI-P02` | Independently migrated original `0008` baseline (clean DB, not post-downgrade), exact financial & audit record preservation on refused downgrade, full affected catalogue comparison, and note that PostgreSQL JSONB can normalize numeric scientific notation before function execution. | Final MVP / Pilot |
| **SF-P02** | `PI-R01`, `PI-R02`, `WR-D01`, `FI-P02` | Exact entitlement grant/revoke audit counts, observed DB lock contention, deterministic concurrent membership revocation, entitlement revocation, workspace archival, user suspension, session & entitlement expiry during processing (both orders). | Pilot & Launch |
| **SF-P03** | `DI-P01` | Independent Business Brief mid-calculation session revocation test (current test revokes during Intelligence compute; Brief starts already revoked). | Pilot & Launch |
| **SF-P04** | `SF-F07`, `FI-P03`, `C-06` | Broader representative financial validation pack (service, manufacturing/distribution, AR-heavy, AP-heavy, zero-balance, multi-company/snapshot, reconciliation mismatch, duplicate invoices, unsupported advances/credit notes, concentration thresholds, 7/14/30d horizons, extreme values). | Live Customer Pilot |


## Phase 3F.3 Final Browser & Customer Acceptance Findings (`BA-GAP-01`–`BA-GAP-03`)

See [`15_Phase_3F3_Final_Browser_Acceptance_Matrix.md`](15_Phase_3F3_Final_Browser_Acceptance_Matrix.md) for the full `BA-F01`–`BA-F10` matrix.

| Finding | Severity | Summary | Blocks |
|---|---|---|---|
| **BA-GAP-01** | Low–Medium (UX) | `oversized.xlsx` (`>5 MiB`) returns HTTP `413` from FastAPI, but Uvicorn resets the socket before draining the 5+ MiB body (`net::ERR_CONNECTION_RESET`), so `UploadWizard` shows generic `Failed to fetch` without a client-side `5 MiB` pre-flight check. | Pre-Pilot polish |
| **BA-GAP-02** | Low (A11y) | Mobile `Menu` button omits `aria-expanded` attribute (`null` closed and open). | Pre-Pilot polish |
| **BA-GAP-03** | Low–Medium (Mobile CSS) | `#/receivables` at `360×800` expands `html`/`body`/`main` to `670px` wide (horizontal overflow from `.two-col` / `.fin-table`). | Pre-Pilot polish |


## Phase 3F.3 Final Closure — `BA-GAP-01`–`03` Fixed & `BA-P01`–`05` Preserved

- **`BA-GAP-01`–`BA-GAP-03`:** All three fixed and verified in real browser (see `15_Phase_3F3_Final_Browser_Acceptance_Matrix.md`, screenshots `17`–`19`).
- **Residual Browser Acceptance Gates (`BA-P01`–`BA-P05`):** Explicitly preserved as open until satisfied in local/staging acceptance (see Section 6 of `15_Phase_3F3_Final_Browser_Acceptance_Matrix.md`).
  - `BA-P01` — Complete workbook browser journey (`BA-F01`, `BA-F02`)
  - `BA-P02` — Authorization lifecycle (`BA-F03`, `FE-P01`)
  - `BA-P03` — Export integrity (`BA-F04`, `BA-F08`, `FE-P02`)
  - `BA-P04` — Disconnect & resource lifecycle (`BA-F07`, `WR-D02`)
  - `BA-P05` — Remaining customer acceptance (`BA-F05`, `BA-F06`)


## Phase 3F.4.1 Operational Readiness Planning Package

- Branch: `phase3f/production-operational-readiness` (docs-only draft PR, unmerged; zero external provisioning, zero expenditure).
- Documents: `16_Phase_3F4_Production_Deployment_Architecture.md`, `17_Phase_3F4_Authentication_and_Identity_Acceptance_Plan.md`, `18_Phase_3F4_Data_Residency_Retention_and_Privacy.md`, `19_Phase_3F4_Backup_Recovery_and_Operational_Security.md`, `20_Phase_3F4_Infrastructure_Cost_and_Founder_Decisions.md`, `21_Phase_3F4_Residual_Gate_Execution_Register.md`.
- Local `pg_dump` drill empirically confirmed `FORCE RLS` blocks plain `pg_dump` under `agentcloud_migrator` (`agent_entitlements`).


### Phase 3F.4.1 Corrections (`OP-R01`–`OP-R09`)

- Added deliverables `22`–`25` (`22_Phase_3F4_Managed_PostgreSQL_Compatibility_Assessment.md`, `23_Phase_3F4_Local_Backup_Restore_Acceptance_Report.md`, `24_Phase_3F4_Parser_Resource_and_Hosting_Capacity_Report.md`, `25_Phase_3F4_Operational_Readiness_Correction_Matrix.md`).
- Updated `16`, `18`, `19`, `20`, and `21` with verified findings: Render has **no India region** (`singapore` processing residency), `MAX_CONCURRENT_PARSES = 2` is **hardcoded**, `sslmode=verify-full` required, `pg_dump --schema-only` succeeded (`208,338 B`, `0 CREATE ROLE`) while full data restore remains blocked pending superuser/managed backup, and `OP-R08` zero silent downgrades confirmed.

- **Existing SanMitra Infrastructure Reuse Assessment (`26`–`28`):** Read-only audit of `D:\sanmitra_unified-Next` confirmed `sanmitra-unified-next-staging-sg` (`plan: starter`, `512 MB`, `region: singapore`, `fastapi 0.109.1`, `SQLAlchemy 2.0.25`, `HS256` JWT) is **incompatible** for same-service mounting (`Option A`). Recommended **Option B** (separate AgentCloud service in existing Render account).

- **Confirmed Founder Decision — OCI Mumbai (`29`–`32`, 15 December 2026):** `OPS-D01` confirmed as **OCI Mumbai (`ap-mumbai-1`, existing `VM.Standard.E2.1.Micro`, `1 GB`, `Ubuntu 22.04`, Always Free)**. Deliverables: `29_Phase_3F4_OCI_Deployment_Architecture_and_Decision_Record.md`, `30_Phase_3F4_OCI_Secure_Deployment_Runbook.md`, `31_Phase_3F4_OCI_Capacity_and_Staging_Acceptance_Plan.md`, `32_Phase_3F4_OCI_Cost_Quota_and_Operational_Risk_Assessment.md`. All mandatory security/financial/operational gates remain open.

- **Phase 3F.4.2A Pre-Flight Update (15 December 2026):** Closed both Founder confirmations (Always Free Tier, not PAYG; `instance-20260729-1637` exclusively available for AgentCloud). Stopped cleanly prior to VM start because `oci` CLI is not installed and the original SSH private key was not found locally (`33`, `34`).
