# Local Development — Phase 3A

## Prerequisites

- Python 3.11+ (the current local environment has Python and the backend libraries available).
- Node.js 20.19+ or 22.12+ for Vite 8; this workspace has Node 24.12.0.
- Dependencies in `backend/requirements*.txt` and `frontend/package.json` are proposed only. Do not install them until the package approval request has been accepted. The dependency check workflow is manually gated by an explicit approval input.

## Backend

From `backend/`:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/api/health`. Expected JSON: `{"status":"ok"}`. This is a liveness check and does not test a database, authentication, or tenant isolation.

Run the focused tests from `backend/`:

```powershell
python -m pytest tests -q
```

## Frontend

From `frontend/`, after package installation is separately approved:

```powershell
npm run dev
```

Open the local Vite URL shown in the terminal. Vite proxies `/api` to `http://127.0.0.1:8000`. Run `npm run build` for type checking and a production bundle. Neither command should be run until dependencies are approved and installed.

## Database and migrations

No database is required to start the health API. Alembic now requires an explicit `DATABASE_URL` and fails before connecting when it is missing. SQLite is allowed only when `AGENTCLOUD_ENV` is explicitly `development` or `test`; an unset environment defaults to production in both application settings and the migration scaffold. Set `AGENTCLOUD_ENV=development` explicitly for local SQLite use. No migration has been generated or executed. Do not point this scaffold at a production or customer database. PostgreSQL is a proposed future dialect using `postgresql+psycopg://`; no driver is installed and no database endpoint was contacted.

## Environment

`backend/.env.example` documents variable names only. Load actual values through a local secret manager/environment; do not commit `.env`, credentials, or production values. There are currently no required secrets.

## Available local tooling

During Phase 3A setup: Node 24.12.0 and npm 11.6.2 were available; Python packages already present included FastAPI 0.109.0, Uvicorn 0.41.0, SQLAlchemy 2.0.52, Alembic 1.18.3, pytest 9.1.1, and httpx 0.27.2. No packages were installed. Docker and `psql` were not available, so no PostgreSQL-backed check was possible. `npm.ps1` is blocked by local PowerShell execution policy; `npm.cmd` is available.
