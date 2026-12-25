# Phase 3F.4.1 — Residual Gate Execution Register

- **Status:** `proposed` (complete reconciliation of **all** open Phase 3F gates — zero mandatory requirements downgraded)
- **Baseline:** `main` @ `cb776407dc5de0f6f726fe210751a46aa031235a` (PR #32 merged, `BA-GAP-01`–`03` fixed)

---

## 1. Classification Key

- **MVP:** Required before final official MVP acceptance (`Phase 3F.5`).
- **Pilot:** Required before **any** external customer pilot business ingests real financial data.
- **Commercial:** Required before commercial launch / public paid onboarding.
- **Multi-Op:** Required before multi-operator or expanded team deployment.

---

## 2. Reconciled Residual Gate Register

| Gate | Area / Requirement | Local or External Staging? | Classification | Current Status |
|---|---|---|---|---|
| **SF-P01** | Independently migrated original `0008` baseline (clean DB), exact preservation on refused downgrade, full catalogue comparison, JSONB scientific notation note | **Local** (PostgreSQL 16) | **MVP** | Open |
| **SF-P02** | Exact entitlement grant/revoke audit counts, observed DB lock contention, deterministic concurrent membership/entitlement revocation, archival, suspension, session & entitlement expiry (both orders) | **Local** (PostgreSQL 16 + CI) | **Pilot** | Open |
| **SF-P03** | Independent Business Brief mid-calculation session revocation test | **Local** (PostgreSQL 16) | **Pilot** | Open |
| **SF-P04** | Broader representative financial validation pack (service, manufacturing, AR-heavy, AP-heavy, zero-balance, multi-company/snapshot, mismatches, duplicates, advances/credit notes, concentration, 7/14/30d, extreme values) | **Local** | **Pilot** | Open |
| **BA-P01** | Complete workbook browser journey via actual file chooser (no sandbox limits), template download click, negative upload recovery, timeout (`408`) / overload (`503`) UI copy, browser missing due dates & missing control totals | **Local** (Playwright or manual desktop Chrome) | **MVP** | Open |
| **BA-P02** | Live entitlement revocation, live membership revocation, network 2-failure concealment, authorized recovery, bg/fg tab switch, delayed response / in-flight switch (`54.97s` is 1 single sample, not max guarantee) | **Local** + **Staging** | **Pilot** | Open |
| **BA-P03** | Actual clipboard content inspection, downloaded `.md` byte-level inspection, actual print / print-preview verification, cross-export financial/lineage equality, revoked/changed-context export block, `RI-MVP-01` in actual exported files | **Local** (manual/scripted Chrome) | **MVP** | Open |
| **BA-P04** | Deterministic disconnect during isolated parsing, before persistence, during active DB transaction, after confirmed commit, child process lifecycle, tx/audit outcomes, semaphore recovery, deployed reverse-proxy behavior | **Local** (deterministic) + **Staging** (proxy) | **Pilot** (proxy at **Staging**) | Open |
| **BA-P05** | Snapshot History pagination `>25`, full keyboard nav & focus order, accessible status announcements, actual print layout, active-session archived workspace rejection, comprehensive accessibility review | **Local** | **Commercial** (archived rejection **MVP**) | Open |
| **FI-P03 / C-06** | Independent financial accuracy validation against accountant-checked expected outputs | **Local** (synthetic + founder CA review) | **Pilot** | Open |
| **PI-R01 / PI-R02** | Entitlement concurrency residuals & operator audit invariants | **Local** (CI operator role) | **Pilot** | Open |
| **DI-P01 / DI-P03** | Final report authorization parity (incl. Brief mid-calc revocation) | **Local** | **Pilot** | Open |
| **FE-P01–FE-P03** | Periodic revalidation edges, export boundary verification, nested validator residuals | **Local** + **Staging** | **Pilot** | Open |
| **WR-D01 / WR-D02** | Remaining authorization race orders & cancellation/disconnect semantics | **Local** | **Pilot** | Open |
| **WR-B03** | Preserve 5-role least-privilege DB boundary in deployed environments | **Staging** | **Pilot** | Open |
| **WD-07 / WD-08** | Workspace lifecycle recovery / founder policy decisions | **Founder / Local** | **Commercial** | Open |
| **ED-F01** | Individually authenticated human operator identity (single founder credential approved for pilot) | **Staging / Prod** | **Multi-Op** | Open |
| **IS-03** | Live Supabase Auth session lifecycle, refresh, JWKS rotation, global logout, provider revocation | **External Staging** (Supabase) | **Pilot** | Open (Blocked on `OPS-D02/03`) |
| **IS-04** | Production server-derived identity, pinned issuer/audience, region-locked hosting | **External Staging** | **Pilot** | Open (Blocked on `OPS-D01/02`) |
| **IS-05** | Safe telemetry, log redaction, data residency & zero financial/PII leakage in deployed stack | **External Staging** | **Pilot** | Open |
| **SR-07** | Cross-route business security acceptance under live Supabase JWTs | **External Staging** | **Pilot** | Open (Blocked on `IS-03`) |
| **OPS-01–OPS-07** | Live Supabase Auth, SMTP/email verify, secret vault, TLS/CORS/headers, rate limiting, managed backups + restore drill, monitoring/alerts, incident response | **External Staging / Prod** | **Pilot** (`OPS-07` hardening before **Commercial**) | Open (Blocked on Founder spend/infra approval) |

---

## 3. Recommended Execution Sequence

1. **Now (Zero Spend, Local):** Close Founder decisions `OPS-D01`–`OPS-D08` and run remaining local-only gates (`SF-P01`, `SF-P03`, `SF-P04`, `BA-P01`, `BA-P03`, `BA-P04` deterministic portion).
2. **After Founder Infra Approval (`Phase 3F.4.2`):** Provision **staging** environment (Supabase `ap-south-1`, FastAPI host, Resend SMTP, TLS/CORS, backups).
3. **Live Staging Acceptance (`Phase 3F.4.3`):** Execute `IS-03`, `IS-04`, `IS-05`, `SR-07`, `WR-B03`, `BA-P02`, `BA-P04` reverse-proxy check, and real backup/restore drill.
4. **Final MVP Acceptance (`Phase 3F.5`):** Consolidated go/no-go review for official MVP → controlled customer pilot (≤5 businesses) → commercial launch.


---

## `OP-R08` Reconciliation Note — Zero Silent Downgrades (14 December 2026)

Per independent review **`OP-R08`**, original mandatory deadlines remain preserved verbatim and are **not** silently downgraded to Pilot or Commercial:
- **`FI-P01`, `FI-P02`, `FI-P03`, `C-01`–`C-06`, `RI-MVP-01`**: All mandatory financial integrity, workbook safety, and advisory safety requirements remain active MVP/Pilot gates (with `C-01`–`C-05` implemented & verified in Phases 3C/3D/3F.2, and `C-06`/`FI-P03` broader accountant validation pack open under `SF-P04`).
- **`BA-P01`, `BA-P03`, `SF-P01`, `BA-P05` (archived rejection)**: Remain **MVP** gates (do **not** defer to commercial).
- **`SF-P02`, `SF-P03`, `SF-P04`, `BA-P02`, `BA-P04`, `PI-R01`, `PI-R02`, `DI-P01`–`DI-P03`, `FE-P01`–`FE-P03`, `WR-B03`, `WR-D01`, `WR-D02`, `IS-03`–`IS-05`, `SR-07`, `OPS-01`–`OPS-07`**: Remain mandatory **Pilot** gates before **any** external customer business ingests real financial data.
- **`ED-F01` (multi-operator), `WD-07`/`WD-08`, `BA-P05` (full a11y audit)**: Remain **Commercial / Multi-Op** gates.
- Any downgrade of a mandatory MVP gate requires **explicit written Founder approval**.


---

## Cross-Ref — Existing SanMitra Ecosystem Reuse (`26`–`28`)

No residual gate (`SF-P01`–`04`, `BA-P01`–`05`, `IS-03`–`05`, `SR-07`, `OPS-01`–`07`, `WR-B03`) is relaxed or bypassed by sharing a Render account or domain. AgentCloud retains independent auth, independent 5-role `FORCE RLS` DB boundary, independent entitlements, and independent deployment/rollback (`26`–`28`).


---

## OCI Decision Preserves All Mandatory Gates (`29`–`32`, 15 December 2026)

Selecting **OCI Mumbai (`OPS-D01`)** does **not** waive or downgrade any residual gate (`OP-R03` full backup/restore, `SF-P01`–`04`, `BA-P01`–`05`, `FI-P01`–`03`, `DI-P01`–`03`, `FE-P01`–`03`, `WR-D02`, `RI-MVP-01`, `IS-03`–`05`, `SR-07`, `OPS-01`–`07`). `OP-R04` remains **open** until SMTP, CDN (if used), telemetry, backups, support access, and subprocessors are verified.
