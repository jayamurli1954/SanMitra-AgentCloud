# SanMitra AgentCloud Plans

Current checkpoint (24 December 2026): PRs `#35`–`#43` (Phase R2 Slices 1–9, covering deterministic code slices for all 18 approved Virtual CFO responsibilities `CFO-01`–`CFO-18`) are merged into `main` at `7005c6d` (Alembic head `20261224_0012`, `13` `FORCE RLS` tables, `126/126` CI & security checks green including Trivy, CodeQL, Semgrep, and live PostgreSQL 16). Production readiness, staging/B4 gates, draft PR `#33`, and independent Founder/accountant sign-offs (`SF-P04`, `FI-P03`, `C-06`) remain open.

Previous checkpoint (17 December 2026): PR #32 merged at `cb776407`. See [development handover](docs/00_Project_Governance/AI_Agent_Development_Handover.md).

## Historical phase records

| Phase | Objective | Status / exit gate |
|---|---|---|
| 0 | Project foundation and strategy | Complete |
| 1 | Product requirements and architecture planning | Complete; PR #1 merged |
| 2 | Targeted reuse validation and synthetic PoC | Complete as PoC; PR #2 merged; not production readiness |
| 3A | Application foundation and engineering architecture | Complete and technically accepted (not production readiness); PR #3 merged at `fa9aae94`, PR #4 merged at `4ad47a2a`, Linux dependency CI run `48738291793` passed 7/7 checks, PR #5 merged |
| 3B.0 | Phase 3B architecture, threat model, and decision register | Complete and formally closed (PR #6 merged at `10d91857`; `DR-01`–`DR-08` approved, `AC-01`–`AC-08` addressed, `IS-01`–`IS-05` carried forward) |
| 3B.1 | PostgreSQL schema, migrations, RLS, and Linux CI `postgres:16` | Complete and merged (PR #7 merged at `814dcd8a`, commit `e12086a`, Linux CI run `48771692017` passed 2/2; 26/26 backend tests + 21/21 Phase 2 tests; not production readiness) |
| 3B.2A | Authentication architecture, Supabase feasibility, threat model, ADRs | Complete and merged (PR #9 merged at `e9fc03f9`, commit `62faf33c`, Linux CI run `48797626733` passed 2/2; `ADR-013`–`ADR-016` approved; `AR-01`–`AR-08` & `FC-01`–`FC-06` addressed) |
| 3B.2B | Authentication foundation (`AuthProvider`, JWT verifier, `httpx2`, deps) | Complete and merged (PR #11 merged at `2bd6718c`, commit `539f3ef1`, Linux CI run `48839548686` passed 2/2; 47/47 backend + 21/21 Phase 2 tests; `IR-01`–`IR-07` & `FR-01`–`FR-04` closed; no routes mounted; not production readiness) |
| 3B.2C | Identity lifecycle management (`sync.py`, same-session role check, 409 collision, `SR-07`) | **Complete and merged** (PR #14 merged at `eb44be04`, head `341fd39f`, Linux CI run `49204256050` passed 2/2; `71/71` local & Linux backend + `21/21` Phase 2; `IC-01`–`IC-07` & `FC-C01`–`FC-C03` closed; no routes mounted; not production readiness) |
| 3B.2D | Session management (`auth_sessions` migration `20261214_0003`, 4 `SECURITY DEFINER` fns, `IS-03`) | **Complete and merged** (Stage 1 PR #16 merged at `fca31c0b`; Stage 2 PR #17 merged at `92859214`, head `4cc8a6c7`, Linux CI run `49217883707` passed 2/2; `88/88` local & Linux backend + `21/21` Phase 2; `SD-01`–`SD-05`, `SD-R01`–`SD-R10`, `D-IMP01`–`D-IMP05`, `DI-R01`–`DI-R08`, `FA-D01`–`FA-D03` closed; no routes mounted; not production readiness) |
| 3B.2E | Database identity, persistent audit & request-scoped security integration (migrations `20261214_0004`–`0006`, 4 `/api/v1/auth/*` endpoints) | **Complete and merged** (PR #19 merged at `ef606fc8`, head `a4688bb1`, Linux CI run `49236590281` passed 2/2; `96/96` local & Linux backend + `21/21` Phase 2; `EI-R01`–`EI-R09`, `FE-01`–`FE-07`, `FC-E01`–`FC-E04` closed; unconditional atomic session+audit persistence; atomic 5-arg `logout-all`; not production readiness) |
| 3B.2F | Consolidated authentication security acceptance (`F-A01`–`F-A07`, `FA-F01`–`FA-F04`, `AR-01`–`AR-08`, `FC-01`–`FC-06`) | **Complete and merged** (PR #21 merged at `273ee52e`, head `6ef2e65e`, Linux CI run `49248275753` passed 2/2: `106 passed in 6.80s`; `106/106` local backend + `21/21` Phase 2 = `127/127`; real PG audit trigger rejection & real `0005` compat check; **not production readiness**) |
| 3B.3 | Workspace management & RBAC (`3B.3A`–`3B.3C`, migration `20261214_0007`, 10 `/api/v1/workspaces` endpoints) | **Complete and merged** (PR #23 at `e8b112bc`; PR #24 at `09d15571`, head `d5d96a74`, Linux CI run `49275538459` passed 2/2; `119/119` backend + `21/21` Phase 2 = `140/140`; `WR-D01` reverse-order races & `WR-D02` ASGI disconnect carried forward) |
| 3B.4 | Agent catalogue & workspace entitlements (`agent_catalogue`, `agent_entitlements`, `20261214_0008`, `operator_cli.py`, `ED-01`, `ED-R01`–`ED-R03`, `ED-F01`–`ED-F02`) | **Complete and merged** (PR #25 merged at `c889bd8b`, head `873bb9b2`, Linux CI run `49282943823` passed 2/2; `121 passed, 1 skipped` local + `21/21` Phase 2; `ED-F03` partially covered, residuals in `PI-R01`/`PI-R02`) |
| 3B.5 | Customer onboarding (`GET /api/v1/onboarding/status`, idempotent `POST /api/v1/onboarding/workspace`, `ON-R01`–`ON-R03`) | **Complete and merged** (PR #26 merged at `5089287a`, head `772ecfeb`, Linux CI run `49285498759` passed 2/2; `ON-R03` residuals tracked under `PI-R01`/`PI-R02`) |
| 3B.6 | Platform integration (12-step E2E journey, partial `ED-F03`/`ON-R03` tests, `PI-R01`–`PI-R03` doc corrections, Phase 3C handover) | **Complete and merged** (PR #27 merged at `47c606aa`, head `7aa1a6f`, Linux CI run `49290364982` passed 2/2; `128/128` live on prior head `aa979766` run `49286160938`; `PI-R01`, `PI-R02`, `IS-03`–`IS-05`, `SR-07`, `WD-07`, `WD-08`, `WR-B03`, `WR-D01`, `WR-D02`, `ED-F01`, `C-01`–`C-06`, live Supabase Auth/SMTP/prod gates carried forward) |
| 3C | Secure workbook ingestion (`3C.1`–`3C.3`, migration `20261214_0009`, 9 `FORCE RLS` tables, `openpyxl==3.1.5` + `defusedxml==0.7.1`, `CD-01`–`CD-07`, `FI-R01`–`FI-R10`) | **Complete and merged** (PR #28 merged at `f251b046`, head `14faba3`, Linux CI run `49302062596` passed 2/2; `135/135` live on `a4f510f` run `49295632557`; `FI-P01`–`FI-P03`, `C-05`, `C-06`, `PI-R01`, `PI-R02`, and prod gates preserved) |
| 3D | Financial intelligence and Business Brief (`3D.1`–`3D.3`, `ID-01`–`ID-08`, `DI-R01`–`DI-R07`, `DI-F01`–`DI-F05`, zero new migrations/deps) | **Complete and merged** (PR #29 merged at `28ee8c21`, head `32689cc`, Linux CI run `49309878977` passed 2/2; `142/142` live on `25c2bd6` run `49308744737`; `DI-P01`–`DI-P03`, `FI-P01`–`FI-P03`, `PI-R01`–`PI-R02`, `C-06`, and prod gates preserved) |
| 3E | Customer dashboard and reports (`3E.1`–`3E.3`, `FE-01`–`FE-08`, `FE-F01`–`FE-F08`, 9 React 19 modules, inline SVG charts, runtime validators, approved logo, 6 browser screenshots, `frontend-checks` CI) | **Complete and merged** (PR #30 merged at `64e60fab`, head `7378480e`, CI `49326631114` passed 3/3: `142/142` backend, `8/8` frontend). Residual `FE-P01`–`FE-P03` carried to Phase 3F. **Not production readiness.** |
| 3F | Integration, security and MVP acceptance (`3F.1`–`3F.5`, incl. `FE-P01`–`FE-P03` & `RI-MVP-01`) | **3F.2 merged** (PR #31 at `14795362`, rev `20261214_0010`, `SF-P01`–`SF-P04` recorded). **3F.3 browser acceptance in draft PR #32** (unmerged; prod auth lockout, `RI-MVP-01` UI, responsive `360/768/1024/1440px`). Phase 3F.4 awaits Founder authorization. |
| R2 | Virtual CFO Domain Implementation (Slices 1–9, `CFO-01`–`CFO-18`, rev `20261224_0011`–`0012`, `13` `FORCE RLS` tables, zero new deps) | **Complete and merged as vertical slices** (not production readiness): PR #35 (`2032dde`, `CFO-17/18` + Trivy/CodeQL/Semgrep CI + `pre-commit-check.ps1`), PR #36 (`ea4c4a3`, `CFO-04/05`), PR #37 (`1c04774`, `CFO-03/06`), PR #38 (`3914798`, `CFO-07/08`), PR #39 (`0fe4755`, `CFO-09/10`), PR #40 (`1ed0317`, `CFO-11/16`), PR #41 (`1f325ac`, `CFO-13` Board Pack), PR #42 (`81435bf`, `CFO-12` compliance obligations), PR #43 (`7005c6d`, `CFO-14/15` + Board Pack `CFO-12`). All 9 PRs passed `14/14` checks (`126/126`). Open gates `SF-P04`, `FI-P03`, `C-06`, B4, staging, and PR #33 remain separately gated. |
| 4 | Customer pilots and commercial launch | Pending approval; requires security, operational and commercial readiness (targets: Pilot 20 Jan 2027, Launch 1 Feb 2027) |
| Post-MVP | Shared Financial & Regulatory Intelligence Engine & Creditor Liability Intelligence (`CLI-001`–`CLI-008`) | **Strategic proposal recorded** (`docs/21_Post_MVP_Financial_Regulatory_Intelligence/`); awaiting future Founder approval & primary-source legal verification. |
| Legal AI | 9-agent strict reuse-only Legal AI Workforce (5 R1 + 4 R2 incl. shared `#16` Compliance Calendar) | **Portfolio approved (14 Dec 2026); implementation deferred** behind finance-first roadmap — see [`docs/12_Legal_AI_Workforce/00_Revised_Legal_AI_Workforce_Reuse_Plan.md`](docs/12_Legal_AI_Workforce/00_Revised_Legal_AI_Workforce_Reuse_Plan.md) |

## Historical Phase 3A scope boundary

Allowed: application skeleton, architecture decision records, minimal liveness/connectivity demonstration, configuration and migration scaffolding, safe error/logging conventions, focused tests, CI foundation, local setup instructions, and phase-correct documentation.

Not included: authentication, workspace/tenant implementation, entitlements, workbook upload/parser, financial calculations, customer report/dashboard, external AI, live integrations, production infrastructure, paid service provisioning, deployment, real customer data, or edits to the reference repositories.

## Mandatory follow-on controls from Phase 2

1. Unknown due dates are separately counted/valued and excluded from confirmed overdue amounts and aging buckets.
2. Missing control totals are disclosed as unavailable/not independently reconciled; mismatches block report generation.
3. Credit notes, advances and overpayments are unsupported until explicit contracts exist; never silently discard or net them.
4. Workbook ingestion requires robust file-signature/type checks, compressed/decompressed resource limits, sheet/row/cell/formula/external-content policy, safe user errors, timeouts, and cleanup.
5. Correct the documented Business Brief mojibake without rewriting its historical PoC calculations.
6. 21/21 tests refer only to the synthetic Phase 2 PoC; reference tests were not run, Cloud mounts were not verified, and no production security or tenant-isolation proof exists.

See [`docs/08_Implementation/00_Phase_3A_Architecture_and_Scope.md`](docs/08_Implementation/00_Phase_3A_Architecture_and_Scope.md) and [`docs/08_Implementation/06_Phase_2_Correction_Register.md`](docs/08_Implementation/06_Phase_2_Correction_Register.md).


## Historical review record — Phase 3F.3 Final Browser Acceptance Status (`BA-F01`–`BA-F10`)

- **Branch:** `phase3f/browser-customer-acceptance` (draft **PR #32**, unmerged).
- **Consolidated Matrix:** [`docs/20_Phase_3F_Security_Financial_MVP_Acceptance/15_Phase_3F3_Final_Browser_Acceptance_Matrix.md`](docs/20_Phase_3F_Security_Financial_MVP_Acceptance/15_Phase_3F3_Final_Browser_Acceptance_Matrix.md).
- **Newly Logged Minor Findings:** `BA-GAP-01` (`oversized.xlsx` client-side size guard), `BA-GAP-02` (mobile menu `aria-expanded`), `BA-GAP-03` (`#/receivables` `670px` horizontal overflow at `360×800`).
- **Stop Gate:** Leave PR #32 open/draft/unmerged. Do not start Phase 3F.4 until separate founder authorization.


### Phase 3F.3 Closure Update

- `BA-GAP-01`–`BA-GAP-03` fixed and verified (`10/10` frontend tests, real browser screenshots `17`–`19`).
- Residual gates **`BA-P01`–`BA-P05`** explicitly retained alongside `SF-P01`–`SF-P04` and existing Phase 3F gates.
- Authorized next stage after PR #32 merge: **Phase 3F.4.1** operational readiness planning (docs-only, zero external provisioning, zero expenditure).


## Phase 3F.4.1 — Production Operational Readiness Planning

- **Branch:** `phase3f/production-operational-readiness` (branched from merged PR #32 `cb776407dc5de0f6f726fe210751a46aa031235a`).
- **Deliverables:** Documents `16`–`21` in `docs/20_Phase_3F_Security_Financial_MVP_Acceptance/`.
- **Stop Gate:** Leave Phase 3F.4.1 PR open/draft/unmerged. Do not provision external services or spend money without explicit Founder authorization of `OPS-D01`–`OPS-D08`.

- **Corrections (`OP-R01`–`OP-R09`):** Added documents `22`–`25` and updated `16`, `18`–`21` on draft **PR #33** (unmerged). All provisional Founder decisions (`OPS-D01`–`OPS-D08`) remain **proposed** pending Hostinger hPanel plan verification and explicit Founder approval.

- **Existing SanMitra Ecosystem Reuse (`26`–`28`):** Completed read-only audit of `D:\sanmitra_unified-Next` & `D:\SSDV` on draft **PR #33** (unmerged). Recommends **Option B** (separate AgentCloud service in existing Render account). Zero modifications to reference repos, Render, DNS, or external services.

- **Confirmed `OPS-D01` (`29`–`32`):** OCI Mumbai (`instance-20260729-1637`, `VM.Standard.E2.1.Micro`) selected as primary AgentCloud host; `PR #33` remains **draft and unmerged**. Do not start VM, modify VCN/DNS, convert to PAYG, or provision Supabase until Phase 3F.4.2 authorization.

- **Phase 3F.4.2A (`33`, `34`):** Stopped cleanly per Section 4 & 11 stop conditions (original OCI SSH private key & `oci` CLI not present on workstation). PR #33 remains draft and unmerged awaiting key location/recovery approval.
