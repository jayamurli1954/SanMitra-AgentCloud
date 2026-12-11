# Engineering Governance

## Evidence labels
Use Founder-confirmed, Proposed, Verified in source, Repository-declared, Historical reported, Inferred, and Open precisely. A proposal does not become approved by appearing in a document.

## Phase controls
1. Approve requirements and scope.
2. Inspect existing capabilities and contracts.
3. Record files, dependencies, risks, and rollback.
4. Obtain founder approval before implementation.
5. Implement in a controlled branch; run scoped automated checks.
6. Independently review and validate in staging.
7. Obtain founder acceptance before release.

Phase 3A and Phase 3B.0 are formally closed. **Phase 3B.1 (PostgreSQL schema, RLS, and Linux CI)** is currently authorized on `phase3b/postgresql-rls-foundation`; keep work within the approved 3B.1 scope and submit a draft PR for independent review without merging. Phases 3B.2–3B.6, 3C–3F, and 4 each require separate approval. Do not install proposed dependencies before presenting package, purpose, security implications, and install requirements for approval.

## Repository protection
D:\sanmitra_unified-Next and D:\SSDV are read-only references. Existing local changes and untracked items are protected user work. Never reset, clean, stash, overwrite, stage, commit, switch branches, or push them for AgentCloud.

## Data, finance, and AI
Do not inspect/disclose secrets, production databases, or customer records for planning. Financial output must be deterministic, reconciled, traceable, and regression-tested. AI explains verified values, discloses missing data and assumptions, and does not invent figures. GST/TDS preparation is not filed return or professional sign-off.

## Development responsibilities

- **ChatGPT:** Product architecture, business requirements, PRDs, development prompts, independent code review, and phase acceptance recommendations.
- **Google Antigravity:** Primary development, engineering implementation, debugging, testing, documentation, and GitHub pull requests.
- **Codex:** Optional secondary engineering or review agent when required.
- **Founder:** Business decisions, expenditure approval, final acceptance, and phase authorization.
- **GitHub:** Central source of truth, version control, CI/CD, and audit history.

## Release
No production changes without acceptance, security/accuracy evidence, backup and rollback readiness, and founder authorization.

## Temporary development-only governance exception (GitHub Free)

- **Decision:** Continue using the existing private GitHub Free repository without purchasing a plan upgrade.
- **Unavailable platform controls:** GitHub Environment `required_reviewers` and branch protection rules on `main` are unavailable on private GitHub Free repositories.
- **Scope limit:** This exception applies strictly to development phases with no production deployment, no customer data, and no production credentials.
- **Compensating procedural controls:** Mandatory pull request workflow, independent review (ChatGPT), founder-only merge approval, `dependency-installation` environment branch policy restricted to `phase3a/foundation-corrections`, and explicit founder-authorized manual dispatch of `foundation-dependency-checks.yml`.
- **Accepted risk:** Procedural controls do not prevent a user with sufficient repository permissions from bypassing them at the GitHub platform level.
- **Mandatory reassessment:** Reassess GitHub plan/platform-enforced branch and environment protections before any production deployment, customer data onboarding, or commercial launch.
