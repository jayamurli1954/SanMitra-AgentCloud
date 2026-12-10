# Phase 3A Dependency Review and Approval Request

**Reviewed:** 10 December 2026
**Status:** Proposed candidates only; installation and security approval remain open.

No packages were installed or upgraded for this review. No lockfiles were generated. Package metadata and upstream release/advisory pages were reviewed as a point-in-time check; this is not a resolved dependency-tree audit, compatibility test, or security sign-off.

## Recommendation

Retain the current Python candidates provisionally for a controlled install and compatibility run. Update Vite from 8.4.1 to 8.4.2 before any frontend install: 8.4.2 was released on 8 December, updates non-major and Rolldown dependencies, and is newer than the manifest candidate. Keep React and React DOM paired at 19.3.1, TypeScript at 7.0.2, React type packages at their listed pins, and `@vitejs/plugin-react` at 6.3.1 pending a resolved peer-dependency tree and build. These are candidate pins, not an approved production set.

FastAPI 0.166.0 was published on 9 December, after the existing 0.165.2 pin. Its release adds lifespan dependencies. Keep 0.165.2 as the conservative test candidate for this scaffold until the transitive Starlette/Pydantic resolution and tests are checked; compare 0.166.0 during the approved install review. The selected set should be approved only after compatibility, provenance, and advisory checks against the generated lockfiles.

## Candidate inventory

| Package | Candidate | Recommendation and review notes |
|---|---:|---|
| FastAPI | 0.165.2 | Retain temporarily. 0.166.0 is newer and adds lifespan dependencies; both releases lack PyPI provenance in the reviewed release pages. Check Starlette/Pydantic resolution before approval. |
| SQLAlchemy | 2.1.10 | Retain. Current upstream release as of 10 Dec; PyPI shows provenance. Includes the internal identifier/literal injection fix described in GHSA-r8f3-r58r-x62g. 2.1 migration and dialect compatibility remain untested. |
| Alembic | 1.20.1 | Candidate only. PyPI release page showed no provenance. Review its SQLAlchemy compatibility in the resolved environment before approval. |
| Uvicorn | 0.56.0 | Candidate only. PyPI shows provenance, but this is a very recent release and the project metadata classifies it as beta. Verify interaction with the error middleware in a local ASGI run before treating server-log behavior as verified. |
| HTTPX | 0.29.0 | Candidate only. PyPI showed no provenance. It is used by FastAPI TestClient; verify the resolved Starlette/TestClient compatibility. |
| pytest | 9.2.0 | Retain as a test-only candidate; verify compatibility with the Python 3.11 runner and resolved plugins. |
| React / React DOM | 19.3.1 | Retain as a matching pair; npm marks React 19.3.1 as the current stable tag in the reviewed listing. |
| `@types/react` | 19.3.3 | Retain; npm lists a TypeScript 7.0 compatibility tag. |
| `@types/react-dom` | 19.3.0 | Retain provisionally; check its peer/type compatibility with the React types at install time. |
| `@vitejs/plugin-react` | 6.3.1 | Retain provisionally. This release is recent; validate its Vite peer range and plugin behavior with the pinned toolchain. |
| TypeScript | 7.0.2 | Retain provisionally; current stable tag in the reviewed npm listing. Type checking has not run. |
| Vite | **8.4.2** | Update the 8.4.1 manifest pin before install. 8.4.2 is the upstream 8 Dec release. It includes dependency updates and bug fixes. A critical Vite advisory affects earlier release ranges; 8.4.2 is outside the published affected ranges. A separate beta-only advisory affected 8.4.0-beta.1, not this stable pin. |

## Database driver

Use the synchronous Psycopg 3 SQLAlchemy dialect, explicitly written as `postgresql+psycopg://` in `DATABASE_URL`. It aligns with the synchronous SQLAlchemy engine and Alembic scaffold. SQLAlchemy does not bundle a PostgreSQL DBAPI driver. Driver installation and an actual PostgreSQL compatibility run remain pending separate package approval; no database endpoint was contacted. Do not silently fall back to SQLite outside `development` or `test`.

## Advisory and provenance findings

- SQLAlchemy 2.1.10's upstream release notice describes GHSA-r8f3-r58r-x62g and PyPI exposes provenance for its release artifacts.
- PyPI showed trusted-publishing provenance for Uvicorn 0.56.0. Alembic 1.20.1, HTTPX 0.29.0, and FastAPI 0.165.2 did not show provenance on the reviewed release pages. FastAPI 0.166.0 also did not show provenance.
- The Vite maintainers list GHSA-p4f5-76q4-ffq7 as critical. The affected ranges end before 8.4.2; the current pin is outside those ranges. GHSA-qppr-rxr4-jjq2 is limited to 8.4.0-beta.1 and does not apply to stable 8.4.2.
- These targeted checks do not replace `pip-audit`, `npm audit`, lockfile review, or a complete transitive advisory scan. In particular, the `npm audit` result for the generated lockfile is still open.

## Approval and verification sequence

1. Founder approves or revises the exact candidate package set and authorizes installation.
2. Generate and review backend and frontend lockfiles; inspect resolved versions, package scripts, peer constraints, and provenance.
3. Run `pip-audit` and `npm audit` against the resolved sets; assess each finding instead of treating a clean direct-dependency list as a full audit.
4. Run the manual GitHub Actions workflow `Approved foundation dependency checks` only after that explicit approval. Its required boolean input defaults to `false`.
5. Run a clean install, backend tests, TypeScript build, frontend production build, and local browser-to-API check. Do not claim these passed before execution.

The workflow is manually dispatched and skips its job unless `dependency_installation_approved` is explicitly true. This guard does not itself grant approval; a founder must first approve the candidate set and installation.

## Sources reviewed

- [FastAPI 0.165.2 on PyPI](https://pypi.org/project/fastapi/0.165.2/) and [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/)
- [SQLAlchemy 2.1.10 release notice](https://www.sqlalchemy.org/blog/), [SQLAlchemy 2.1.10 on PyPI](https://pypi.org/project/SQLAlchemy/2.1.10/)
- [Alembic 1.20.1 on PyPI](https://pypi.org/project/alembic/1.20.1/), [Uvicorn 0.56.0 on PyPI](https://pypi.org/project/uvicorn/0.56.0/), [HTTPX 0.29.0 on PyPI](https://pypi.org/project/httpx/0.29.0/)
- [React 19.3.1 on npm](https://www.npmjs.com/package/react), [React types on npm](https://www.npmjs.com/package/@types/react), [React Vite plugin on npm](https://www.npmjs.com/package/@vitejs/plugin-react), [TypeScript on npm](https://www.npmjs.com/package/typescript)
- [Vite 8.4.2 upstream release](https://github.com/vitejs/vite/releases/tag/v8.4.2), [Vite advisories](https://github.com/vitejs/vite/security/advisories), [GHSA-qppr-rxr4-jjq2](https://github.com/advisories/GHSA-qppr-rxr4-jjq2)
