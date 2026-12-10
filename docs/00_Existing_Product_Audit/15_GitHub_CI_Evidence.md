# GitHub Repository & CI Evidence

## SanMitra Technologies — Commit History, CI/CD, Release, and Deployment Verification

**Verified**: 2026-12-09
**Method**: `git remote -v`, `git rev-list --count HEAD`, `git log`, `git tag`, workflow file inspection, public GitHub pages.

---

## 1. Repositories

| Repository | URL | Visibility | Branch | Commits | Latest tag |
|---|---|---|---|---|---|
| `sanmitra_unified-Next` | https://github.com/jayamurli1954/sanmitra_unified-Next | Public | `main` | **876** | `backend-v1.3.0` |
| `SSDV` | https://github.com/jayamurli1954/SSDV | Public | `main` | **15** | `v1.0.0` |

### 1.1 Unified — recent history (verified)

| Date | Commit | Message |
|---|---|---|
| 2026-12-07 | `e5760539` | fix(security): only voucher approvers may post bank statement vouchers |
| 2026-12-06 | `c554699b` | fix(security): sanitise logged request values, stop leaking exception text |
| 2026-12-06 | `57185cc8` | refactor(business): break service ↔ services/indexes import cycle |
| 2026-12-05 | `9cabcd8c` | fix(officemitra-agents): keep Tally 'Cr' payables, default Indian FY start |
| 2026-12-04 | `1c18f2d5` | feat(demo): auto-enable OfficeMitra AI agents for the demo tenant |
| 2026-12-04 | `d7f33a88` | feat(officemitra): software-agnostic AI agents runtime + Morning Brief |
| 2026-12-03 | `78367e49` | feat(security): quantum-readiness inventory, PQ TLS check, secret-length warning |
| 2026-12-02 | `78eda668` | Merge PR #14: LegalMitra citation trust (case-citation gate, Citation Checker, SC Judgment Finder, Terms & Privacy v2.0) |

### 1.2 SSDV — recent history (verified)

| Date | Commit | Message |
|---|---|---|
| 2026-11-19 | `b488475` | fix(installer): correct demo-book script path in Windows build |
| 2026-11-19 | `c833537` | feat(desktop): Load demo books button for new installs and trials |
| 2026-11-19 | `0b7100d` | fix(desktop): apply Streamlit settings before starting the packaged app |
| 2026-11-19 | `c5138f9` | fix(desktop): pin Streamlit below 1.62 so the installed app loads |
| 2026-11-19 | `e45a2b9` | feat(licensing): signed licences, free trial and plan enforcement |
| 2026-11-17 | `5a41258` | Add Virtual CFO toolkit for CA firms: triage, runway, budgets, mapping, sign-off, client charts |
| 2026-09-14 | `94e990f` | Add GSTR-2B quality gate and purchase-register import for live ITC recon |

---

## 2. CI/CD Workflows

### 2.1 Unified — 15 workflows

| Workflow | Purpose |
|---|---|
| `ci.yml` | Backend CI: repository safety checks, compile checks, route-contract checks, pytest |
| `codeql.yml` | GitHub CodeQL static security analysis (Python) |
| `security-trivy.yml` | Dependency, secret, and misconfiguration scanning |
| `semgrep.yml` | Static application security testing |
| `global-e2e-playwright.yml` | Cross-product Playwright end-to-end tests |
| `accounting-stability-gate.yml` | Accounting invariant/stability gate |
| `daily-ops-check.yml` | Daily operational check |
| `keep-alive.yml` | Keep-alive for hosted services |
| `legalmitra-weekly-smoke.yml` | Weekly LegalMitra smoke test |
| `mitrabooks-shell-smoke.yml` | MitraBooks shell smoke test |
| `release-tag.yml` | Creates versioned release tags after release preflight |
| `render-deploy.yml` | Manual staging/production deploy to Render |
| `render-staging-autodeploy.yml` | Staging auto-deploy to Render |
| `vercel-staging-deploy.yml` | Staging deploy to Vercel |
| `ci-red-alert.yml` | CI failure alerting |

### 2.2 SSDV — 1 workflow

| Workflow | Purpose |
|---|---|
| `desktop.yml` | Builds the Windows/macOS desktop installer (PyInstaller + Streamlit packaging) |

---

## 3. Release and Rollback Discipline

From the unified repository README:

- Production releases use tags like `backend-v1.2.3`, matching the `VERSION` file.
- Rollback uses the previous known-good `backend-v*` tag, not an arbitrary branch head.
- `release-tag.yml` runs a release preflight before creating the tag.
- `render-deploy.yml` deploys manually to staging or production.

**Audit note**: this is stronger release governance than the earlier audit represented.

---

## 4. Test Evidence

| Area | Files | Notes |
|---|---|---|
| Unified backend | **596** test files | Accounting, GST, TDS, bank recon, legal stages 3–6, MandirMitra, GruhaMitra, OfficeMitra, auth, security, tenant isolation |
| SSDV | **65** test files | MIS, forecast, Tally, GST, MSME 43B(h), licensing, desktop packaging |
| Frontend | **8** Playwright e2e files | Cross-product browser flows |
| CI | 15 workflows | Includes e2e, CodeQL, Semgrep, Trivy, accounting stability gate |

**Not measured**: line/branch coverage percentage, mutation testing, load/performance tests.

---

## 5. Deployment Topology (verified)

| Layer | Platform | Evidence |
|---|---|---|
| Frontend | Vercel | `frontend/.vercel`, `frontend/vercel.json`, `vercel-staging-deploy.yml` |
| Backend | Render | `render.yaml`, `render-deploy.yml`, `render-staging-autodeploy.yml` |
| API proxy | Vercel rewrite `/api/*` → `https://sanmitra-unified-next-staging-sg.onrender.com/api/*` | `frontend/vercel.json` |
| Host routing | `mitrabooks`, `legalmitra`, `gruhamitra`, `officemitra`, `mandir-public` → sub-apps | `frontend/vercel.json` redirects/rewrites |
| Database | MongoDB + PostgreSQL (managed) | `app/db/`, README architecture section |

### 5.1 Product host map (from README)

| Live domain | Product context | `X-App-Key` | Accounting model |
|---|---|---|---|
| `www.legalmitra.sanmitratech.in` | LegalMitra | `legalmitra` | Legal data isolated; billing can integrate with accounting |
| `www.gruhamitra.sanmitratech.in` | GruhaMitra | `gruhamitra` | Posts through shared MitraBooks double-entry engine |
| `www.mandirmitra.sanmitratech.in` | MandirMitra | `mandirmitra` | Posts through shared MitraBooks double-entry engine |
| `www.mitrabooks.sanmitratech.in` | MitraBooks ERP shell | `mitrabooks` (switches to `mandirmitra`/`gruhamitra`) | Shared double-entry engine |

---

## 6. Repository-Declared Scope and Remaining Gaps

The unified README states the active scope is **GruhaMitra, MandirMitra, MitraBooks, and LegalMitra**. OfficeMitra is the read-only ERP vault / MIS layer (and SSDV is its standalone implementation). InvestMitra is explicitly excluded.

README-declared remaining work:

- Hosted destructive mutation reconfirm on the demo business tenant after staging credential drift.
- MandirMitra opt-in demo-tenant mutation and production signoff (donation/seva/refund/fund).
- GST/TDS human compliance review; outputs remain "preparation" until a CA signs filing.
- Live GST IRP/e-way bill APIs and live bank payout execution remain deferred.
- GruhaMitra housing unit/resident lifecycle and remaining society workflows in the ERP shell.
- Print/PDF polish, CA staff-per-book assignment, pricing client caps.
- Operator maker-checker signoff for opening/year-end.
- AR/AP netting / set-off not implemented (planned Phase 4).

---

## 7. What This Changes in the Audit

| Earlier claim | Verified reality |
|---|---|
| "No tests" | 596 unified + 65 SSDV + 8 Playwright e2e |
| "No CI" | 15 workflows including CI, CodeQL, Semgrep, Trivy, e2e, release, deploy |
| "No frontend" | Multi-product React/Vite PWA in `frontend/`, plus separate product repos |
| "No billing" | Razorpay billing service, webhook, pricing, entitlement gating |
| "No release discipline" | Semver tags (`backend-v1.3.0`), preflight, tag-based rollback |
| "Commercially early" | True for conversion/support leverage; false for product existence |

**Still real gaps** (unchanged by the above):
- Activation and conversion are not instrumented.
- Support is manual and solo-bound.
- Application-level metrics/tracing/structured logging are absent.
- Three products lack published pricing.
- SSDV is single-tenant and needs adaptation for hosted AgentCloud.
- Coverage percentage is unknown.

---

## 8. Verification Commands Used

```powershell
git -C "D:\sanmitra_unified-Next" remote -v
git -C "D:\sanmitra_unified-Next" rev-list --count HEAD          # 876
git -C "D:\sanmitra_unified-Next" log -8 --date=short --pretty=format:"%h %ad %s"
git -C "D:\sanmitra_unified-Next" tag --sort=-creatordate
git -C "D:\SSDV" rev-list --count HEAD                           # 15
git -C "D:\SSDV" log -8 --date=short --pretty=format:"%h %ad %s"
git -C "D:\SSDV" tag --sort=-creatordate
Get-ChildItem "D:\sanmitra_unified-Next\.github\workflows" -File
Get-ChildItem "D:\SSDV\.github\workflows" -File
```

Public pages: `https://github.com/jayamurli1954/sanmitra_unified-Next`, `https://github.com/jayamurli1954/SSDV`.

---

*This document is the evidence base for the corrected maturity, CI, and deployment statements in docs 07, 09, 10, and 13.*