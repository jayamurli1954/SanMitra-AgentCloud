# Phase 3A Implementation and Corrective Review Report

**Status:** Phase 3A technically accepted and closed (development foundation only; not production readiness).
**Date:** 11 December 2026
**Initial implementation:** PR #3 merged at `fa9aae94d4eafe50ed3c1821b313fb5a13ead40a`.
**Corrective PR #4:** Merged under conditional acceptance at `4ad47a2a72cafbfe71dfc071cead00580bdbde41`.
**Linux CI correction PR #5:** `phase3a/linux-ci-correction` (Linux-tested commit `24fbe2e68ef27e7b75bcce8612e2afa69a70d88a`), approved for merge following successful Linux verification.

## Corrective actions from the independent review (10 December 2026)

| Review finding | Corrective action / evidence |
|---|---|
| Factory boundary in ADR did not match module-level construction | Implemented `create_app()` and retained the module-level ASGI export for Uvicorn. |
| Error log extras were not rendered; server could receive re-raised errors | Added ASGI middleware that emits a JSON log event containing only route template and exception class, returns a generic 500 before exceptions reach the server, and aborts a partially started response with a sanitized server-side error so clients detect truncation. Middleware behavior is covered by negative tests; live Uvicorn checks are recorded below. |
| SQLite fallback could be used accidentally | Removed Alembic's default SQLite URL. Alembic now requires `DATABASE_URL`, treats an unset environment as production, and permits SQLite only for explicit development/test. Engine factory requires an explicit environment and rejects blank URLs and non-local SQLite. |
| PostgreSQL DBAPI driver was unspecified | Added Psycopg 3.3.10 binary extra for the approved local dialect smoke check and documented `postgresql+psycopg://`. Import and dialect construction passed; no database connection was attempted. PyPI artifacts had no provenance. |
| Dependency pins and Vite 8.4.2 comparison were stale | Updated Vite to 8.4.2 and refreshed the dependency review with release, provenance, compatibility and advisory findings. No package was upgraded beyond the approved pins. |
| Dependency-aware tests/build lacked locks and Python audit | Revised the manual workflow to require committed hashed Python locks and `package-lock.json`, use hash-enforced installs/`npm ci`, run `pip-audit`/`npm audit`, and target a GitHub Environment that must have required reviewers configured. Workflow was not run. Existing PR CI remains syntax-only. |
| TypeScript config excluded Vite config | Added `vite.config.ts` to `tsconfig.json` and `src/vite-env.d.ts` for Vite CSS import typing; the approved TypeScript and production build passed. |
| Report and project docs described PR #3 as open | Updated status to record the verified merge and separate corrective review. The review confirms merge at `fa9aae94d4eafe50ed3c1821b313fb5a13ead40a`. |

## Initial verification evidence before dependency approval (10 December 2026)

| Check | Result | Evidence / limits |
|---|---|---|
| Baseline backend tests before changes | PASS: 3 passed, 2 warnings | Ran `python -B -m pytest -p no:cacheprovider -s tests -q` from `backend/` on the reviewed baseline; warnings were Starlette multipart and HTTPX TestClient deprecations. |
| Corrective backend tests | PASS: 7 passed, 3 warnings | Ran `python -B -m pytest -p no:cacheprovider -s tests -q` from `backend/`. Added default environment, SQLite policy, and safe error/logging coverage. Warnings are Starlette multipart deprecation and HTTPX TestClient shortcut deprecation. |
| Python syntax/compile | PASS | Ran `python -m compileall -q backend/app backend/migrations backend/tests`. |
| Missing `DATABASE_URL` migration safeguard | PASS | Invoked Alembic `current` with both variables unset; it exited on the explicit `DATABASE_URL` error before creating a connection. |
| Dependency-aware CI | Not run | Required-reviewer configuration for the GitHub Environment is unverified. |
| Frontend TypeScript/build | Not run before approval | Later controlled result is recorded below. |
| Browser-to-API proxy | Not run before approval | Later controlled result is recorded below. |
| PostgreSQL driver/migration | Not run before approval | Later dialect smoke result is recorded below; no DB connection or migration. |
| ASGI server traceback behavior | Not run before approval | Later live Uvicorn result is recorded below. |
| Reference repositories / production | Not accessed | No changes, customer data, deployment, paid resources, or production systems. |

## Boundaries and remaining risks

The changes remain within Phase 3A foundation and documentation. No authentication, workspaces, ingestion, financial calculations, customer reports, production infrastructure, or Phase 3B work was added. Phase 2 correction gates remain unchanged. The dependency review is a point-in-time direct-package review, not a lockfile-resolved audit or production security approval. Phase 3A remains unaccepted until the separate corrective PR is reviewed and required dependency-enabled checks are approved and completed.

## Controlled dependency verification - 11 December 2026

Founder approval was received for the exact candidate set listed in the dependency approval request. This authorizes development verification only. It is not production approval, deployment authorization, or Phase 3B authorization.

### Starting state and environment

- Repository: `D:\SanMitra-AgentCloud`; branch: `phase3a/foundation-corrections`; base: `main` at `fa9aae94d4eafe50ed3c1821b313fb5a13ead40a`.
- Verification started from clean commit `00e81f2a23ca48a7cea68bdfcd8e298435e2ace9`; final code, tests, locks, logo, and report are being committed to the same branch and existing PR #4.
- OS: Microsoft Windows NT 10.0.26300.0; Python 3.11.9; Node.js 24.12.0; npm 11.6.2; uv 0.9.18.
- All application packages were installed locally in ignored `backend/.venv`; no global dependency installation was performed. Frontend installation used `npm ci --ignore-scripts`.

### Lockfiles and integrity

| Lockfile | Resolved entries | SHA-256 |
|---|---:|---|
| `backend/requirements.lock` | 21 runtime packages, all exact-pinned and hashed | `F3145DA9BC0C3B1DC4A545F400B20C6BE1D9AC6E41C98AB63D506E4E00179183` |
| `backend/requirements-dev.lock` | 54 runtime and development/audit packages, all exact-pinned and hashed | `D55BF9B81957BCA984F808BB558F161C87A85369CB5401BB221EA74064F5CB01` |
| `frontend/package-lock.json` | lockfile v3; 70 package records including optional platform entries | `9DDD9B714DFB56B14B1838BF5EB6A2A900AB91A37A5C9043CBA306B9EB360597` |

The approved direct versions resolved exactly as approved: FastAPI 0.165.2, SQLAlchemy 2.1.10, Alembic 1.20.1, Uvicorn 0.56.0, psycopg and psycopg-binary 3.3.10, HTTPX 0.29.0, pytest 9.2.0, pip-audit 2.10.1, React and React DOM 19.3.1, `@types/react` 19.3.3, `@types/react-dom` 19.3.0, `@vitejs/plugin-react` 6.3.1, TypeScript 7.0.2, and Vite 8.4.2. Complete transitive pins and artifact hashes are recorded in the lockfiles.

### Dependency authenticity and security

- `uv pip compile --generate-hashes` generated the Python lockfiles from the official PyPI index; the clean install enforced those hashes with `uv pip install --require-hashes`.
- `npm ci --ignore-scripts` installed the reviewed npm lock. Lock inspection found only optional `fsevents` 2.3.3 with an install script; lifecycle scripts were disabled for the local verification. The frontend build passed without them.
- `npm audit --audit-level=high`: no vulnerabilities. `npm audit signatures`: 25 packages had verified registry signatures and 14 packages had verified attestations.
- `pip-audit` against each complete hash-pinned lock with `--no-deps --disable-pip`: no known vulnerabilities in runtime or development sets. `--no-deps` was used because every transitive package is explicitly present and pinned in the generated locks.
- Release provenance was not present for every PyPI artifact in the earlier direct-package review; hashes establish artifact integrity against the reviewed registry metadata, not universal publisher provenance. The Psycopg artifacts and several Python packages had no published provenance in the reviewed release pages. No package version was substituted.
- No secrets or credentials were added in the changed files.

### Backend, Phase 2 regression, and driver checks

- `python -B -m pytest -s -q -p no:cacheprovider` from `backend/` (earlier baseline at `86d8bf5` before consolidation tests): **8 passed, 1 warning**. See the Consolidated Final Verification section below for the latest **11 passed** result. The warning is Starlette's deprecation of its HTTPX TestClient integration in favor of `httpx2`; the approved package set was not changed.
- `python -B -m pip check`: no broken requirements.
- Alembic `current` with blank `DATABASE_URL`: failed with the intended explicit configuration error before creating a connection.
- Existing synthetic Phase 2 tests with already-installed global `openpyxl` 3.1.5 and pytest 9.1.1: **21 passed**. No Phase 2 package was installed or changed.
- Psycopg 3.3.10 imported; SQLAlchemy constructed a `postgresql+psycopg` engine and reported the expected dialect/driver. No database connection was opened. This does not establish PostgreSQL integration compatibility.

### Frontend and live runtime

- `npm run build`: TypeScript 7.0.2 checking `src` and `vite.config.ts` passed; Vite 8.4.2 production build passed. The check exposed a missing Vite CSS declaration; `src/vite-env.d.ts` now supplies it.
- The shell uses the user-provided SanMitra logo and corrected malformed display punctuation.
- Browser verification through Vite's same-origin proxy: backend stopped showed `Local API unavailable`; after backend restart and page reload it showed `Local API connected`.
- Live Uvicorn health route on loopback returned `{"status":"ok"}`. A separate in-memory test-only app returned a generic 500 for an unexpected exception. The synthetic exception sentinel was absent from logs.
- A streaming route that failed after sending partial content produced an HTTPX `RemoteProtocolError` for an incomplete chunked body, rather than a successful completed response. Uvicorn emitted only the sanitized `Response failed after start.` traceback; no secret sentinel or request identifier appeared. Access logging was explicitly disabled for this live error test. Default Uvicorn access logs can include raw request paths, so future routes must not place sensitive identifiers in URLs and runtime access-log policy must be explicitly reviewed.
- All local test server processes were stopped after verification. No external database, production service, customer data, or reference repository was accessed.

### GitHub Actions gate and acceptance matrix

The prior Foundation checks passed at starting commit `00e81f2a23ca48a7cea68bdfcd8e298435e2ace9`; no Foundation check has yet run on the final verification head. The dependency workflow itself was not dispatched. The GitHub connector rejected the repository Environments endpoint, so required-reviewer configuration for `dependency-installation` could not be verified. Do not run the workflow until a repository administrator confirms or configures the environment with required reviewers and limits allowed branches to the corrective development branch. The environment-scoped workflow reference alone is not an approval control. No control was bypassed.

| Criterion | Result | Remaining gate |
|---|---|---|
| Corrective application factory, DB safeguards, safe errors | Pass | Independent PR review |
| Backend lock install and package consistency | Pass | None locally |
| Backend suite and Phase 2 synthetic regression | Pass (baseline `86d8bf5`): 8/8 and 21/21 | Superseded by 11/11 in Consolidated Final Verification; Phase 2 remains PoC-only evidence |
| Python and npm vulnerability scans | Pass: no known findings | Review any future findings |
| Registry signatures and available npm attestations | Pass: 25 signatures, 14 attestations | Python provenance is not universal |
| Frontend TypeScript and production build | Pass | None locally |
| Browser API unavailable/recovery | Pass | Local preview only |
| Live Uvicorn sanitized error and incomplete stream | Pass with test access logging disabled | Production server/access-log policy remains open |
| Psycopg import/dialect construction | Pass | No PostgreSQL integration test |
| Protected GitHub dependency workflow | Not run | Admin must verify required reviewers; then workflow run remains pending |
| Independent final review and founder Phase 3A acceptance | Pending | Keep PR #4 draft and unmerged until accepted |

Phase 3A final acceptance remains pending. Phase 3B and production approval remain out of scope.

### Changed-file summary

- Backend: safe error middleware, partial-stream regression test, hashed runtime and development locks.
- Frontend: npm lock, Vite client type declaration, brand header and CSS, user-provided logo asset.
- Documentation: implementation report, dependency approval/verification record, local development and architecture status, and `PLANS.md`.
- No workflow file, reference repository, production system, or customer data was changed.

## Consolidated Final Verification — 11 December 2026 (Google Antigravity)

Following the handover to Google Antigravity as primary development agent, a final consolidation and verification pass was executed on `phase3a/foundation-corrections` (PR #4) starting from commit `94a742b54f013c537b20b4b44563be5e9893b3f8`.

### Additional corrective actions verified

| Item | Change / Verification |
|---|---|
| DB & Alembic URL validation consistency | Extracted `validate_database_url()` in `backend/app/db/session.py` and reused it in `backend/migrations/env.py` so both paths normalize whitespace, reject blank URLs, and enforce case-insensitive SQLite restriction (`make_url(...).get_backend_name().lower() == "sqlite"`) outside `development`/`test`. |
| Permanent Alembic regression tests | Added unit and subprocess CLI tests in `backend/tests/test_foundation.py` verifying blank `DATABASE_URL` and `  SQLITE:///agentcloud.db  ` rejection in `production`. |
| CI & local Node/npm alignment | Updated `.github/workflows/foundation-dependency-checks.yml` to `node-version: "24.12.0"` and `npm ci --ignore-scripts` to match the verified local setup. |
| Status & ignore hygiene | Updated `README.md` to reflect PR #3 merged / PR #4 open on `phase3a/foundation-corrections`, added `*.tsbuildinfo` to `.gitignore`, and recorded revised development responsibilities in `docs/00_Project_Foundation/01_Engineering_Governance.md` and `06_Development_Log.md`. |

### Consolidated verification results

- **Backend suite (`backend/.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -s tests -q`):** **11 passed, 1 warning** (`5.60s`). All 8 prior tests plus 3 new URL/Alembic safeguard tests passed. The remaining `StarletteDeprecationWarning` (`httpx` vs `httpx2` in `starlette.testclient`) is test-client-only and does not affect runtime FastAPI/Uvicorn behavior; it is retained because `HTTPX 0.29.0` is the approved pin.
- **Python syntax & package consistency:** `python -m compileall -q backend/app backend/migrations backend/tests` exited `0`; `python -m pip check` reported `No broken requirements found`.
- **Dependency & supply-chain audits:**
  - `backend/requirements.lock` (21 runtime packages, SHA-256 `F3145DA9BC0C3B1DC4A545F400B20C6BE1D9AC6E41C98AB63D506E4E00179183`): `pip-audit --no-deps --disable-pip` found **0 vulnerabilities**.
  - `backend/requirements-dev.lock` (54 runtime+dev packages, SHA-256 `D55BF9B81957BCA984F808BB558F161C87A85369CB5401BB221EA74064F5CB01`): `pip-audit --no-deps --disable-pip` found **0 vulnerabilities**.
  - `frontend/package-lock.json` (70 records, SHA-256 `9DDD9B714DFB56B14B1838BF5EB6A2A900AB91A37A5C9043CBA306B9EB360597`): `npm audit --audit-level=high` found **0 vulnerabilities**; `npm audit signatures` verified **25 registry signatures** and **14 attestations**.
  - Note on cross-platform compatibility: Python locks were resolved on Windows (`uv 0.9.18`) and exclude Linux-only wheels unless platform-universal; `frontend/package-lock.json` includes optional platform entries (e.g., `fsevents` 2.3.3 on macOS, skipped on Windows/Linux). Linux CI execution of `foundation-dependency-checks.yml` remains unverified until dispatched.
- **Frontend build (`npm run build`):** `tsc -b && vite build` passed (`208ms`).
- **Live loopback Uvicorn verification:**
  - `create_app()` on `127.0.0.1`: `GET /api/health` returned `200 {"status": "ok"}`.
  - Test-only `SafeErrorMiddleware` app on `127.0.0.1` (`access_log=False`): synthetic failing route returned `500 {"detail": "An unexpected error occurred."}`; synthetic partial-stream route aborted with `RemoteProtocolError: peer closed connection without sending complete message body (incomplete chunked read)` and logged `RuntimeError: Response failed after start.`; zero synthetic secrets or path identifiers appeared in logs. All test processes were terminated.
- **Browser-to-backend Vite proxy verification:** Tested live in browser at `http://127.0.0.1:5173/` against Vite dev server:
  - With backend stopped: rendered `Local API unavailable` and loaded `/sanmitra-logo.png` cleanly.
  - With Uvicorn started on `127.0.0.1:8000` and page reloaded: `/api/health` returned `200` via Vite proxy and rendered `Local API connected`. Both dev servers were terminated afterward.
- **Psycopg dialect check:** `psycopg 3.3.10` imported and SQLAlchemy constructed `postgresql+psycopg` engine without opening any database connection.
- **Phase 2 regression:** `python -B -m pytest -p no:cacheprovider -s validation/phase2 -q` — **21 passed** (`2.19s`; isolated synthetic PoC evidence only).

### GitHub Actions & Environment Protection Blocker

Live `gh api` inspection of `jayamurli1954/SanMitra-AgentCloud` established:
- `Foundation checks` (`.github/workflows/ci.yml`) passed on `94a742b54f013c537b20b4b44563be5e9893b3f8`.
- Environment `dependency-installation` (`id: 30368805073`) exists with `custom_branch_policies: true` (`branch_policy` rule `76139576`), but **no `required_reviewers` protection rule is present**.
- `GET /branches/main/protection` returned HTTP `403`: *"Upgrade to GitHub Pro or make this repository public to enable this feature."*

Because this is a **private GitHub Free** repository, GitHub Environment **required reviewers** and **branch protection rules** are unavailable on the current plan. Per project rules, no plan upgrade was purchased, no control was bypassed, and `foundation-dependency-checks.yml` was **not dispatched**.

**Recommended alternatives for Founder decision:**
1. Accept local hash-enforced verification (`uv` / `pip-audit` / `npm ci --ignore-scripts` / `npm audit`) plus manual founder-only `workflow_dispatch` restricted to `phase3a/foundation-corrections` via the existing `branch_policy`, or
2. Upgrade to GitHub Pro/Team (or change visibility) if GitHub-enforced `required_reviewers` is mandatory before running `foundation-dependency-checks.yml`.

### Phase 3A Acceptance Criteria Matrix

| Criterion | Status | Notes |
|---|---|---|
| Architecture & ADRs documented | Pass | `docs/08_Implementation/00–03` |
| Minimal liveness API & frontend connectivity | Pass | Verified in browser via Vite `/api` proxy |
| DB/Alembic fail-closed safeguards | Pass | Shared `validate_database_url()`, 11/11 backend tests |
| Safe error & sanitized logging | Pass | Unit tests + live loopback Uvicorn verified |
| Approved dependency locks & vulnerability scans | Pass | 0 `pip-audit` / `npm audit` findings |
| Phase 2 correction gates & governance updated | Pass | `06_Phase_2_Correction_Register.md`, `01_Engineering_Governance.md` |
| Protected GitHub Environment (`required_reviewers`) | **Exception Approved (Dev-Only)** | Unavailable on private GitHub Free repo; founder accepted temporary procedural exception |
| Authorised Linux dependency workflow run | **Pending Founder Dispatch** | Founder to manually dispatch `foundation-dependency-checks.yml` on `phase3a/foundation-corrections` |
| Independent review & Founder acceptance | **Pending** | Keep PR #4 draft and unmerged until Linux CI passes and Founder merges |

### Phase 3A Final Closure Gate — Founder Governance Decision

- **GitHub plan & visibility:** Repository remains private on GitHub Free (no upgrade purchased).
- **Temporary development-only governance exception:** Founder accepted the absence of platform-enforced `required_reviewers` and branch protection for development only (no production deployment, no customer data, no production secrets). Procedural compensating controls (PR workflow, independent review, founder-only merge, and `dependency-installation` branch policy verified via `gh api` as restricted to `phase3a/foundation-corrections`) apply, and platform-enforced protections must be reassessed before production deployment.
- **CI alignment:** `.github/workflows/foundation-dependency-checks.yml` now aligns Python lock audits with local verification (`python -m pip_audit -r ... --no-deps --disable-pip`), uses reviewed locks, `--require-hashes`, `npm ci --ignore-scripts`, `permissions: contents: read`, and pinned GitHub Actions SHAs.
- **Mandatory future acceptance requirements:** Production access-log policy (ensuring no sensitive identifiers appear in URLs/access logs) and actual PostgreSQL integration testing (beyond driver/dialect construction) are recorded as mandatory future gates alongside all Phase 2 correction gates in `docs/08_Implementation/06_Phase_2_Correction_Register.md`.

### Conditional Phase 3A Acceptance & Post-Merge Linux Gate — 11 December 2026

- **Temporary public visibility & return to private:** On 11 December 2026, the repository was briefly set to `public` to evaluate GitHub Free governance controls, then returned to `private` (`"private": true`). A read-only scan across all 19 commits found zero API keys, tokens, private keys, DB credentials, or customer data (`backend/.env.example` contains only placeholder values). However, proprietary business strategy, PRDs, audits, and financial formula docs were publicly accessible during that window; pattern-based scanning is not conclusive proof, and it cannot be guaranteed that previously exposed content was not downloaded, cloned, or cached.
- **Docker & WSL2 unavailability:** `docker` is not installed on the development machine and `wsl --list --verbose` shows no installed Linux distributions. Per founder decision, Docker Desktop and WSL2 installation are not authorized or required.
- **Conditional merge authorization:** Founder approved conditional Phase 3A acceptance and authorized merging PR #4 while keeping `phase3a/foundation-corrections` intact (since `dependency-installation` environment restricts dispatch to `phase3a/foundation-corrections`). Immediately after merge places `.github/workflows/foundation-dependency-checks.yml` onto `main`, the founder will manually dispatch the workflow against `phase3a/foundation-corrections` as a mandatory Phase 3A exit gate before Phase 3B authorization.
- **Scope boundary:** This conditional merge is not unconditional Phase 3A acceptance, production approval, or Phase 3B authorization. GitHub Free private-repo governance limitations, compensating procedural controls, and mandatory pre-production reassessment remain in effect.

### Post-Merge Linux CI Run 48736660292 & Import-Path Correction — 11 December 2026

- **Dispatched run:** `https://github.com/jayamurli1954/SanMitra-AgentCloud/actions/runs/48736660292` on `phase3a/foundation-corrections` (`e9c2159a7d91c7d2d3efffd0a3dd952974cab7a6`).
- **Observed Ubuntu Linux results:** Python `3.11.18`, Node.js `24.12.0`, lockfile presence check, and `pip install --require-hashes -r backend/requirements-dev.lock` (including `psycopg-binary 3.3.10`) **passed**. `python -m pytest backend/tests -q` **failed (exit code 2)** during collection with `ModuleNotFoundError: No module named 'app'` because pytest ran from the repository root instead of `backend/`. Subsequent `pip-audit` and frontend steps were skipped.
- **Corrective action (`phase3a/linux-ci-correction`):** Separated dependency installation and backend testing in `.github/workflows/foundation-dependency-checks.yml` so `python -m pytest tests -q` executes with `working-directory: backend`. Reviewed subsequent `pip-audit` (root paths `backend/requirements*.lock`) and frontend (`working-directory: frontend`) steps; no other path issues exist.
- **Preserved integrity:** Zero changes to application source code, backend tests, or dependency lockfiles. All three lockfile SHA-256 hashes remain unchanged.
### Final Phase 3A Closure & Linux Acceptance — 11 December 2026

- **Successful Linux workflow (`ubuntu-latest`):** [Run 48738291793](https://github.com/jayamurli1954/SanMitra-AgentCloud/actions/runs/48738291793) on `phase3a/linux-ci-correction` (`24fbe2e68ef27e7b75bcce8612e2afa69a70d88a`) **passed all 7 checks in 31s**:
  1. Hash-enforced Python dependency installation (`--require-hashes` on `backend/requirements-dev.lock`, 54 packages including `psycopg-binary 3.3.10`): **Passed**.
  2. Backend pytest (`working-directory: backend`, `python -m pytest tests -q`): **11 passed, 1 warning** (`1.29s`; `StarletteDeprecationWarning` for `httpx` vs `httpx2` in test client only).
  3. Python runtime dependency audit (`backend/requirements.lock`): **No known vulnerabilities found**.
  4. Python development dependency audit (`backend/requirements-dev.lock`): **No known vulnerabilities found**.
  5. Locked npm dependency installation (`npm ci --ignore-scripts`): **Passed** (`0 vulnerabilities`).
  6. npm vulnerability audit (`npm audit --audit-level=high`): **0 vulnerabilities**.
  7. TypeScript checking & Vite production build (`npm run build`): **Passed** (`126ms`).
- **Evidence boundaries:**
  - **Locally verified (Windows):** Backend `11/11` pytest, Phase 2 isolated synthetic PoC `21/21` regression, `pip check`, `pip-audit`, `npm audit` / `npm audit signatures` (25 signatures, 14 attestations), `tsc -b && vite build`, live browser Vite `/api` proxy (`unavailable` / `connected`), live loopback Uvicorn error/stream/log checks (`access_log=False`), and Psycopg `3.3.10` dialect construction (no DB connection).
  - **Linux CI verified (`ubuntu-latest`):** Run `48738291793` (all 7 checks above) and `Foundation checks` (`ci.yml`), establishing Windows and Linux compatibility for the tested foundation.
  - **Independent review (ChatGPT):** Verified PR #5 metadata, 3-file corrective diff (zero application source or dependency lock changes), and workflow run `48738291793` step statuses; granted **APPROVED FOR MERGE**.
- **Phase 3A technical acceptance:** Granted by founder and independent review. **This acceptance is for the Phase 3A application foundation only and does not constitute production readiness.**

#### Mandatory Future Requirements Carried Forward

- Actual PostgreSQL integration and migration testing.
- Production access-log security policy.
- Authentication, workspaces, entitlements, and tenant isolation security (Phase 3B+).
- Secure workbook ingestion (Phase 3C).
- All Phase 2 financial integrity correction gates (`docs/08_Implementation/06_Phase_2_Correction_Register.md`).
- Data retention and deletion controls.
- GitHub governance reassessment before production (existing GitHub Free private-repository development-only exception remains in effect).
- Dependency vulnerability reassessment before production.
