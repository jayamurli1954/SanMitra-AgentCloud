# Phase 3A Implementation and Corrective Review Report

**Status:** Initial implementation merged; corrective pass prepared for independent review; Phase 3A final acceptance pending.
**Date:** 10 December 2026
**Initial implementation:** PR #3 merged at `fa9aae94d4eafe50ed3c1821b313fb5a13ead40a`.
**Corrective branch:** `phase3a/foundation-corrections`, based on verified `main` at that commit.
**Corrective PR:** To be opened as a separate draft PR after changes are committed and pushed.

## Corrective actions

| Review finding | Corrective action / evidence |
|---|---|
| Factory boundary in ADR did not match module-level construction | Implemented `create_app()` and retained the module-level ASGI export for Uvicorn. |
| Error log extras were not rendered; server could receive re-raised errors | Added ASGI middleware that emits a JSON log event containing only route template and exception class, returns a generic 500 before exceptions reach the server, and finishes a partially started response. Middleware behavior is covered by a negative test. Live Uvicorn logging was not separately exercised. |
| SQLite fallback could be used accidentally | Removed Alembic's default SQLite URL. Alembic now requires `DATABASE_URL`, treats an unset environment as production, and permits SQLite only for explicit development/test. Engine factory requires an explicit environment and rejects blank URLs and non-local SQLite. |
| PostgreSQL DBAPI driver was unspecified | Added Psycopg 3.3.10 binary extra as an unapproved local dialect-smoke candidate and documented `postgresql+psycopg://`; no driver installed and no PostgreSQL connection attempted. PyPI artifacts had no provenance. |
| Dependency pins and Vite 8.4.2 comparison were stale | Updated Vite candidate to 8.4.2 and refreshed the dependency approval request with current release, provenance, compatibility and advisory findings. No dependency was installed or upgraded. |
| Dependency-aware tests/build lacked locks and Python audit | Revised the manual workflow to require committed hashed Python locks and `package-lock.json`, use `pip install --require-hashes`/`npm ci`, run `pip-audit`/`npm audit`, and target a GitHub Environment that must have required reviewers configured. Workflow was not run. Existing PR CI remains syntax-only. |
| TypeScript config excluded Vite config | Added `vite.config.ts` to `tsconfig.json`; TypeScript compilation remains unverified because packages were not installed. |
| Report and project docs described PR #3 as open | Updated status to record the verified merge and separate corrective review. The review confirms merge at `fa9aae94d4eafe50ed3c1821b313fb5a13ead40a`. |

## Verification evidence

| Check | Result | Evidence / limits |
|---|---|---|
| Baseline backend tests before changes | PASS: 3 passed, 2 warnings | Ran `python -B -m pytest -p no:cacheprovider -s tests -q` from `backend/` on the reviewed baseline; warnings were Starlette multipart and HTTPX TestClient deprecations. |
| Corrective backend tests | PASS: 7 passed, 3 warnings | Ran `python -B -m pytest -p no:cacheprovider -s tests -q` from `backend/`. Added default environment, SQLite policy, and safe error/logging coverage. Warnings are Starlette multipart deprecation and HTTPX TestClient shortcut deprecation. |
| Python syntax/compile | PASS | Ran `python -m compileall -q backend/app backend/migrations backend/tests`. |
| Missing `DATABASE_URL` migration safeguard | PASS | Invoked Alembic `current` with both variables unset; it exited on the explicit `DATABASE_URL` error before creating a connection. |
| Dependency-aware CI | Not run | Manual workflow requires committed lock files and a protected GitHub Environment; package installation remains unapproved. |
| Frontend TypeScript/build | Not run | No frontend dependencies installed. |
| Browser-to-API proxy | Not run | Frontend build/dev server not run. |
| PostgreSQL driver/migration | Not run | No driver installation, external endpoint, or migration execution. |
| ASGI server traceback behavior | Middleware boundary covered by test; live Uvicorn process not run | Must verify in approved dependency-enabled local run before relying on server behavior. |
| Reference repositories / production | Not accessed | No changes, customer data, deployment, paid resources, or production systems. |

## Boundaries and remaining risks

The changes remain within Phase 3A foundation and documentation. No authentication, workspaces, ingestion, financial calculations, customer reports, production infrastructure, or Phase 3B work was added. Phase 2 correction gates remain unchanged. The dependency review is a point-in-time direct-package review, not a lockfile-resolved audit or production security approval. Phase 3A remains unaccepted until the separate corrective PR is reviewed and required dependency-enabled checks are approved and completed.
