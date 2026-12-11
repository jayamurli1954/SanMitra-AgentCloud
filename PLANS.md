# SanMitra AgentCloud Plans

Phase 0–2 are complete. Phase 3A is the only currently authorized implementation phase. Each phase after 3A remains separately gated by independent review and founder approval.

| Phase | Objective | Status / exit gate |
|---|---|---|
| 0 | Project foundation and strategy | Complete |
| 1 | Product requirements and architecture planning | Complete; PR #1 merged |
| 2 | Targeted reuse validation and synthetic PoC | Complete as PoC; PR #2 merged; not production readiness |
| 3A | Application foundation and engineering architecture | Initial PR #3 merged at `fa9aae94d4eafe50ed3c1821b313fb5a13ead40a`; conditional Phase 3A acceptance and PR #4 merge authorized; deferred GitHub-hosted Linux dependency verification (`foundation-dependency-checks.yml` on `phase3a/foundation-corrections`) is a mandatory Phase 3A exit gate before Phase 3B |
| 3B | Authentication, workspace and entitlements | Pending separate authorization |
| 3C | Secure workbook ingestion | Pending separate authorization; must close Phase 2 ingestion security requirements |
| 3D | Financial intelligence and Business Brief | Pending separate authorization; must close Phase 2 financial classification and reconciliation requirements |
| 3E | Customer dashboard and reports | Pending separate authorization |
| 3F | Integration, security and MVP acceptance | Pending separate authorization; must prove service boundary, tenant, entitlement, deletion, and report controls |
| 4 | Customer pilots and commercial launch | Pending approval; requires security, operational and commercial readiness |

## Phase 3A scope boundary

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
