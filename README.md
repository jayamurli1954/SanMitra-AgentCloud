# SanMitra AgentCloud

SanMitra AgentCloud is an independent commercial product. The first product is the CFO Agent with an integrated Business Brief. It is intended to give small and medium businesses traceable financial decision support while they retain their accounting systems.

Current checkpoint (17 December 2026): PR #32 merged at `cb776407`. Governance and Track B1 only are authorized. See [development handover](docs/00_Project_Governance/AI_Agent_Development_Handover.md).

## Historical phase records

- Phase 0 foundation and strategy: complete.
- Phase 1 product requirements and architecture planning: complete; source documents retain draft/proposed status where decisions remain open.
- Phase 2 targeted reuse validation and synthetic PoC: complete as a proof of concept. The 21 passing tests are not production-readiness evidence.
- Phase 3A application foundation: complete and technically accepted (not production readiness); Windows and Linux CI foundation checks passed (PR #3, PR #4, PR #5).
- Phase 3B.0 architecture & security design: complete and merged (PR #6 at `10d91857`).
- Phase 3B.1 PostgreSQL schema, RLS & Linux CI: complete and merged (PR #7 at `814dcd8a`; not production readiness).
- Phase 3B.2A authentication architecture & feasibility: complete and merged (PR #9 at `e9fc03f9`).
- Phase 3B.2B authentication foundation: complete and merged (PR #11 at `2bd6718c`; no auth routes mounted; not production readiness).
- Phase 3B.2C identity lifecycle management: complete and merged (PR #14 at `eb44be04`; no auth routes mounted; not production readiness).
- Phase 3B.2D session management (`auth_sessions` migration `20261214_0003`, `IS-03` revocation/tombstones): complete and merged (PR #16 at `fca31c0b`, PR #17 at `92859214`; no auth routes mounted; not production readiness).
- Phase 3B.2E database identity, persistent audit & request-scoped security integration (migrations `20261214_0004`, `0005`, `0006`, 4 `/api/v1/auth/*` endpoints mounted, unconditional atomic session+audit persistence, atomic `logout-all`): complete and merged (PR #19 at `ef606fc8`; `F-A01`–`F-A07` transferred to Phase 3B.2F; not production readiness).
- Phase 3B.2F consolidated authentication security acceptance (`F-A01`–`F-A07`, `FA-F01`–`FA-F04`, `106/106` local & Linux backend + `21/21` Phase 2): **complete and merged** (PR #21 at `273ee52e`; all 6 Phase 3B.2 work packages formally closed; **not production readiness**).
- Phase 3B.3 workspace management & RBAC (`3B.3A` PR #23 merged at `e8b112bc`; `3B.3B`/`3B.3C` PR #24 merged at `09d15571`, migration `20261214_0007`, 10 `/api/v1/workspaces` endpoints, `119/119` backend + `21/21` Phase 2 = `140/140`, CI run `49275538459` passed): **complete and merged** (supplementary `WR-D01` reverse-order races & `WR-D02` ASGI disconnect carried forward; **not production readiness**).
- Phase 3B.4 agent catalogue & workspace entitlements (`20261214_0008`, `agentcloud_entitlement_ops`, `operator_cli.py`, `ED-01`, `ED-R01`–`ED-R03`, `ED-F01`–`ED-F02`, CI run `49282943823` passed): **complete and merged** (PR #25 at `c889bd8b`; `ED-F03` residual tests added in 3B.5; **not production readiness**).
- Phase 3B.5 customer onboarding (`GET /api/v1/onboarding/status`, idempotent `POST /api/v1/onboarding/workspace`, `ON-R01`–`ON-R03`, CI run `49285498759` passed): **complete and merged** (PR #26 at `5089287a`; **not production readiness**).
- Phase 3B.6 platform integration & Phase 3C handover (`PI-R01`–`PI-R03` tracked): **complete and merged** (PR #27 at `47c606aa`, CI run `49290364982` passed). All Phase 3B platform foundation packages (`3B.0`–`3B.6`) are closed. **Not production readiness.**
- Phase 3C secure financial workbook ingestion (`3C.1`–`3C.3`, migration `20261214_0009`, 9 `FORCE RLS` tables, `openpyxl==3.1.5` + `defusedxml==0.7.1`, `CD-01`–`CD-07`, `FI-R01`–`FI-R10`): **complete and merged** (PR #28 at `f251b046`, CI run `49302062596` passed; `135/135` live on prior head `a4f510f` run `49295632557`). Residual `FI-P01`–`FI-P03` carried to Phase 3F. **Not production readiness.**
- Phase 3D CFO Intelligence & Business Brief (`3D.1`–`3D.3`, `ID-01`–`ID-08`, `DI-R01`–`DI-R07`, `DI-F01`–`DI-F05`, zero new migrations/deps): **complete and merged** (PR #29 at `28ee8c21`, CI run `49309878977` passed; `142/142` live on `25c2bd6` run `49308744737`). Residual `DI-P01`–`DI-P03` preserved. **Not production readiness.**
- Phase 3E Customer Dashboard & Reports (`3E.1`–`3E.3`, `FE-01`–`FE-08`, `FE-F01`–`FE-F08`, 9 React 19 modules, inline SVG charts, runtime validators, approved logo, 6 browser screenshots, `frontend-checks` CI, zero new deps/migrations): **complete and merged** (PR #30 at `64e60fab`; CI `49326631114` passed 3/3: `142/142` backend, `8/8` frontend). Residual `FE-P01`–`FE-P03` carried to Phase 3F. **Not production readiness.**
- Phase 3F Security, Financial & MVP Acceptance (`docs/20_Phase_3F_Security_Financial_MVP_Acceptance/`): **3F.2 merged** (PR #31 at `14795362`, migration `20261214_0010`, CI `49346720801` passed 3/3: `158/158` backend, `9/9` frontend). **3F.3 browser acceptance submitted in draft PR #32** (unmerged; prod auth lockout, `RI-MVP-01` live UI, `Activation pending` fix & `360/768/1024/1440px` sweep verified, `0` console errors). Phase 3F.4–3F.5 remain separately gated.
- Post-MVP Strategic Proposal — Shared Financial & Regulatory Intelligence Engine (`docs/21_Post_MVP_Financial_Regulatory_Intelligence/`, *Delmos Aviation* reference case pending verification, Creditor Liability Intelligence `CLI-001`–`CLI-008`): **proposal only**, awaiting future Founder authorization.

## Product principles

- Keep AgentCloud independently subscribable; existing product billing and tenant plumbing are not assumed to be reusable.
- Financial figures must come from deterministic, reproducible calculations and remain traceable to source evidence.
- AI may explain approved calculation outputs but may not create or change financial figures.
- Build security and tenant boundaries into the design, then prove them with tests at the service boundary before claiming isolation.
- Reference repositories `D:\sanmitra_unified-Next` and `D:\SSDV` are read-only.
- No production deployment, paid infrastructure, customer data, or external AI use without founder approval.

## Historical Phase 3A foundation

Phase 3A establishes a minimal backend health API, a minimal frontend-to-backend connectivity surface, local configuration, database/migration scaffolding, architecture decisions, and no-install CI checks. It does not implement authentication, tenancy, entitlements, workbook ingestion, financial calculations, customer dashboards, or production hosting.

## Historical Phase 3A local setup

See [`docs/08_Implementation/01_Local_Development.md`](docs/08_Implementation/01_Local_Development.md). Dependency manifests are intentionally prepared without installation. Install only after package and security review is approved. Backend health checks can be run with the already available local Python environment; frontend build and live connectivity depend on the separately approved npm install.

## Key documents

- [`GOALS.md`](GOALS.md) — product and engineering goals.
- [`PLANS.md`](PLANS.md) — phase gates and current status.
- [`docs/02_Product_Requirements/17_AgentCloud_Master_PRD_v1.0.md`](docs/02_Product_Requirements/17_AgentCloud_Master_PRD_v1.0.md)
- [`docs/02_Product_Requirements/19_CFO_Agent_MVP_Scope_Draft.md`](docs/02_Product_Requirements/19_CFO_Agent_MVP_Scope_Draft.md)
- [`docs/03_Architecture/18_AgentCloud_Technical_Architecture_Draft.md`](docs/03_Architecture/18_AgentCloud_Technical_Architecture_Draft.md)
- [`docs/07_Reuse_Validation/11_Phase_2_Acceptance_Report.md`](docs/07_Reuse_Validation/11_Phase_2_Acceptance_Report.md)
- [`docs/08_Implementation/00_Phase_3A_Architecture_and_Scope.md`](docs/08_Implementation/00_Phase_3A_Architecture_and_Scope.md)
- [`docs/12_Legal_AI_Workforce/00_Revised_Legal_AI_Workforce_Reuse_Plan.md`](docs/12_Legal_AI_Workforce/00_Revised_Legal_AI_Workforce_Reuse_Plan.md) — approved strict reuse-only 9-agent Legal AI Workforce portfolio (deferred behind finance-first roadmap).

## Repository

The private GitHub repository is [jayamurli1954/SanMitra-AgentCloud](https://github.com/jayamurli1954/SanMitra-AgentCloud). Work proceeds through a scoped pull request and independent review. A local checkout does not prove that Codex Cloud has mounted this repository or its references.


## Historical review record — Phase 3F.3 Final Browser Acceptance (`BA-F01`–`BA-F10`)

- Draft **PR #32** (`phase3f/browser-customer-acceptance`, unmerged) includes the final Phase 3F.3 browser acceptance matrix at [`docs/20_Phase_3F_Security_Financial_MVP_Acceptance/15_Phase_3F3_Final_Browser_Acceptance_Matrix.md`](docs/20_Phase_3F_Security_Financial_MVP_Acceptance/15_Phase_3F3_Final_Browser_Acceptance_Matrix.md) and `16` archived screenshots (`01`–`16`).
- Real-browser onboarding, all 9 customer modules, `invalid_zip.xlsx` `422`, `viewer`/`analyst` role enforcement, `Copy`/`Download Markdown`/`Print` Brief exports, `RI-MVP-01` aged-creditors advisory safety, `BA-F03` live post-revocation concealment (`~46s–54.97s`, zero `₹` remaining), and `BA-F07` live TCP socket disconnect checks are documented honestly alongside 3 minor findings (`BA-GAP-01`–`BA-GAP-03`).
- Additional expenditure: `₹0 / $0`. Phase 3F.4 has **not** commenced.


### Phase 3F.3 Closure Update (`BA-GAP-01`–`03` Fixed)

- `BA-GAP-01` (client-side `5 MiB` workbook guard), `BA-GAP-02` (accessible mobile drawer `aria-expanded`/`aria-controls`/`Escape` focus return), and `BA-GAP-03` (`360px` mobile horizontal overflow fix across Receivables/Payables/Liquidity/History/Brief) are all fixed and verified in a real browser (`19` screenshots archived).
- Residual browser acceptance gates **`BA-P01`–`BA-P05`** remain explicitly open in [`15_Phase_3F3_Final_Browser_Acceptance_Matrix.md`](docs/20_Phase_3F_Security_Financial_MVP_Acceptance/15_Phase_3F3_Final_Browser_Acceptance_Matrix.md).


## Phase 3F.4.1 — Production Operational Readiness Planning (Draft PR, Unmerged)

- Docs-only planning package under [`docs/20_Phase_3F_Security_Financial_MVP_Acceptance/`](docs/20_Phase_3F_Security_Financial_MVP_Acceptance/) (`16`–`21`).
- Covers hosting evaluation (`Supabase`, `Render`, `Vercel`, `Hostinger India KVM`, `Resend`/`Brevo`), live Supabase Auth acceptance plan, India residency & DPDP planning, retention options, local `pg_dump` `FORCE RLS` finding, operational security controls, cost scenarios (staging to 100 businesses), Founder decision register (`OPS-D01`–`OPS-D08`), and reconciled residual gate register.
- **No external services provisioned. Additional expenditure: `₹0 / $0`.**

- **Phase 3F.4.1 Corrections (`OP-R01`–`OP-R09`):** Added [`22`–`25`](docs/20_Phase_3F_Security_Financial_MVP_Acceptance/25_Phase_3F4_Operational_Readiness_Correction_Matrix.md) on draft **PR #33** (unmerged): Supabase migration/backup matrix, local schema-only dump & `FORCE RLS` block report, hardcoded `MAX_CONCURRENT_PARSES = 2` + Windows RSS measurements (`~304 MB` floor → `2 GB+` pilot floor), Render `singapore` processing residency note, `sslmode=verify-full`, upfront vs renewal cost comparison, and reconciled residual gates.

- **Existing SanMitra Infrastructure Reuse (`26`–`28`):** Added read-only audit of `D:\sanmitra_unified-Next` & `D:\SSDV` on draft **PR #33**. Same-service Render reuse (`Option A`) is blocked by `512 MB` Starter RAM, `fastapi 0.109.1`/`SQLAlchemy 2.0.25` conflicts, and `HS256` auth mismatch. Recommended **Option B** (separate AgentCloud service in existing Render account, preserving independent repo, DB, auth, and entitlements).

- **Confirmed Hosting Platform (`OPS-D01`):** **OCI Mumbai (`ap-mumbai-1`, existing `VM.Standard.E2.1.Micro`, Always Free)** — Python 3.11 `venv` + `systemd` + **Caddy** (same-origin React SPA + FastAPI). Supersedes Render Standard proposal (`29`–`32`). Existing SanMitra Render apps untouched. Staging target: `₹0/mo`; pilot est. `~$25–$27/mo` pre-tax (Supabase Pro).

- **Phase 3F.4.2A Status (`33`, `34`):** Both Founder confirmations closed (Always Free Tier, dedicated VM). Stopped cleanly prior to VM start pending location/recovery of the original OCI SSH private key (no password/root SSH, no replacement key generated without approval).
