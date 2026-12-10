# SanMitra AgentCloud — Project Instructions

## Repository boundaries
This repository is the AgentCloud workspace. The reference repositories are read-only:
- jayamurli1954/sanmitra_unified-Next
- jayamurli1954/SSDV

Never alter their working trees or remote refs. Protect local uncommitted work. Do not access production systems, customer records, secrets or credentials.

## Current authorization
Phase 1 was accepted as a planning milestone. Phase 2 targeted source validation and an isolated synthetic proof of concept are authorized on `phase2/targeted-reuse-validation`. Authorization includes documentation and code/fixtures under `validation/phase2/` only. Do not modify product source, change existing financial logic, extract shared libraries, install dependencies, deploy, modify production infrastructure, or perform production transactions. Phase 3 production implementation is not authorized. Open a PR to `main` after Phase 2; do not merge it.

The work is running in a local Codex session. Do not claim Cloud task access unless a Cloud task actually confirms it. GitHub connector access is a separate access path.

## Evidence discipline
Classify evidence as source-verified, repository-declared, executed in isolated PoC, proposed, inferred or open. Pin source findings to exact repository SHAs. Do not report unexecuted tests as passed or infer local uncommitted work from GitHub snapshots.

## Financial and security controls
Use deterministic Decimal calculations and independent expected values. Make as-of date, INR currency, assumptions, missing-data handling and source evidence explicit. No forecasts, autonomous posting, payments, tax filing or external AI narration in the Phase 2 PoC. No tenant-isolation claim without tests against the actual service boundary; synthetic unit tests do not establish SaaS security.
