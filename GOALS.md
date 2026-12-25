# SanMitra AgentCloud Goals

## Product goal
Build an independent, commercially subscribable CFO Agent for small and medium businesses. The first commercial product combines deterministic financial intelligence with an integrated, evidence-linked Business Brief, while customers retain their accounting systems.

## Product invariants
- Financial results are deterministic, reproducible, and traceable to inputs, named formulas, assumptions, and versions.
- Unknown or incomplete data is shown as a limitation; it is not silently converted into a confident financial conclusion.
- AI may explain calculation output but may not invent, calculate, or change figures.
- The product does not autonomously post accounting entries, change books, move money, or file statutory returns.
- AgentCloud remains independent from the two reference products and can be subscribed to separately.
- Security and tenant boundaries are part of the design from the beginning and require negative tests before any isolation claim.

## Current engineering goal
Phases 0–3E, 3F.2/3F.3, and Phase R2 Slices 1–12 plus PR `#49` CI/security/correctness fixes are merged into `main` (`9f2dda29`). Production readiness (live Supabase Auth, operational readiness PR `#33`, staging/B4 gates, and independent Founder/accountant sign-offs `SF-P04`, `FI-P03`, `C-06`) remains separately gated on Founder approval.

## Phase 3A completion conditions
- Architecture and foundational engineering decisions are documented with approved/proposed/open status.
- A minimal backend liveness API and frontend connectivity path are scoped and safely implemented.
- Database configuration and migration scaffolding do not connect to or mutate production data.
- Logging and errors avoid sensitive financial values and secrets.
- Focused tests and no-install CI checks run in the available environment; limitations are explicit.
- Local development and dependency approval requirements are documented.
- Phase 2 corrections, historical evidence, and remaining risks are recorded.
- A scoped pull request is prepared against `main`, left unmerged for independent review.

## Long-term gates
Authentication/workspaces/entitlements (3B), secure workbook ingestion (3C), financial analysis and Business Brief (3D), customer dashboards/reports (3E), integration/security/MVP acceptance (3F), and pilots/commercial launch (4) each require separate review and approval.
