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

Phase 3A application foundation is authorized on `phase3a/application-foundation`. Keep the work within the approved 3A scope and submit a PR for independent review; do not merge. Phases 3B–3F and Phase 4 each require separate approval. Do not install proposed dependencies before presenting package, purpose, security implications, and install requirements for approval.

## Repository protection
D:\sanmitra_unified-Next and D:\SSDV are read-only references. Existing local changes and untracked items are protected user work. Never reset, clean, stash, overwrite, stage, commit, switch branches, or push them for AgentCloud.

## Data, finance, and AI
Do not inspect/disclose secrets, production databases, or customer records for planning. Financial output must be deterministic, reconciled, traceable, and regression-tested. AI explains verified values, discloses missing data and assumptions, and does not invent figures. GST/TDS preparation is not filed return or professional sign-off.

## Release
No production changes without acceptance, security/accuracy evidence, backup and rollback readiness, and founder authorization.
