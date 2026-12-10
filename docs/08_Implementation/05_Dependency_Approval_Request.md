# Dependency Approval Request — Phase 3A

**No installation has been performed.** These exact versions are proposals captured on 10 December 2026. Frontend versions were checked against npm package listings; that is not a security audit or lockfile review. Several current releases are recent, so verify advisories, provenance and lockfile resolution before installation.

## Backend runtime packages

| Package | Proposed version | Purpose | Security / operational implications |
|---|---:|---|---|
| FastAPI | 0.165.2 | HTTP API routing and request/response handling | Recent version; transitive Starlette/Pydantic versions must be resolved and scanned; clean-install compatibility not yet tested |
| Uvicorn | 0.56.0 | Local ASGI server | Recent release; bind only to loopback during local development; production worker/proxy policy remains open |
| SQLAlchemy | 2.1.10 | Explicit database engine/model boundary | Recent major/minor line; database driver is not included; dialect, pooling and migration behavior need later review |
| Alembic | 1.20.1 | Versioned schema migration framework | Migration scripts are privileged data/schema changes; review each before use; none run in 3A |

## Backend development/test packages

| Package | Proposed version | Purpose | Security / operational implications |
|---|---:|---|---|
| pytest | 9.2.0 | Focused API/config tests | Test-only dependency; provenance is available on the PyPI release; third-party plugins are not included |
| httpx | 0.29.0 | FastAPI TestClient transport | Test-only dependency; release has no PyPI provenance; compatibility with chosen FastAPI/Starlette must be confirmed |

## Frontend packages

| Package | Proposed version | Purpose | Security / operational implications |
|---|---:|---|---|
| react / react-dom | 19.3.1 | UI runtime and DOM renderer | Browser runtime supply-chain dependency; pin both to same version |
| @types/react | 19.3.3 | React TypeScript declarations | Build-time only; peer/type compatibility with TypeScript needs verification |
| @types/react-dom | 19.3.0 | React DOM declarations | Build-time only; paired with React types |
| Vite | 8.4.1 | Local dev server and frontend build | Dev server must stay loopback-only; version published days before this review, requiring freshness/advisory checks |
| @vitejs/plugin-react | 6.3.1 | React Fast Refresh and JSX handling for Vite | Build-time code plugin; recent release, inspect transitive dependency and install scripts |
| TypeScript | 7.0.2 | Static type checking | Build-time compiler; exact version pinned, review compatibility with Vite/plugin/types |

No MUI or other component framework is included; the scaffold uses plain CSS to keep the initial dependency set small. The Vite and React plugin releases are recent; review the transitive tree and advisories before installation. Some proposed package releases do not publish PyPI/npm provenance, so pinning alone is not a supply-chain verification.

## Approval requested before install

Founder review should approve, revise, or reject the listed packages and versions. After approval, install only in `backend/` and `frontend/`, generate/commit the lockfile, inspect package scripts and transitive tree, run `pip-audit`/`npm audit` or an approved equivalent, then execute the test/build checks. None of those installation or audit commands was run in Phase 3A preparation.

Sources for package version snapshots: [FastAPI](https://pypi.org/project/fastapi/0.165.2/), [Uvicorn](https://pypi.org/project/uvicorn/0.56.0/), [SQLAlchemy](https://pypi.org/project/SQLAlchemy/2.1.10/), [Alembic](https://pypi.org/project/alembic/1.20.1/), [pytest](https://pypi.org/project/pytest/9.2.0/), [HTTPX](https://pypi.org/project/httpx/0.29.0/), [React](https://www.npmjs.com/package/react), [React DOM](https://www.npmjs.com/package/react-dom), [Vite](https://www.npmjs.com/package/vite), [Vite React plugin](https://www.npmjs.com/package/@vitejs/plugin-react), [TypeScript](https://www.npmjs.com/package/typescript), [React type definitions](https://www.npmjs.com/package/@types/react), [React DOM type definitions](https://www.npmjs.com/package/@types/react-dom). Version availability can change; re-check at install time. PyPI currently lists FastAPI 0.166.0 (Dec 9), but the proposed 0.165.2 pin is an earlier release and avoids selecting a release published only one day before this review. No security audit was performed.
