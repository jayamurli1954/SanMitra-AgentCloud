# AgentCloud development handover · 17 December 2026

Main and the Track B starting point are `cb776407` (PR #32). Phases 0–2 cover strategy, architecture and isolated synthetic reuse validation. Phase 3A established the app, 3B the identity/workspace platform, 3C ingestion, 3D CFO calculations and 3E customer reporting. PRs #31–32 integrated scoped security, financial and browser acceptance. Operational planning lives separately in draft PR #33 at `7fd1db3`. Its CI run 50000308010 passed 158 backend and 10 frontend tests. OCI capacity and ingress findings are documentary evidence. Staging and final MVP acceptance remain open.

The React/TypeScript client calls FastAPI. Authenticated requests bind user and workspace to a PostgreSQL 16 transaction. Membership, role, entitlement, forced row-level security and final session revalidation govern report access. Values-only INR workbooks pass bounded ZIP/XML checks and isolated parsing before normalized rows are persisted. The Decimal engine derives aging, concentration and liquidity from eligible snapshots. The Brief carries source identity and version into JSON, Markdown and text.

The Founder authorizes governance and B1 on `phase3f/trackb-local-acceptance`. Freeze synthetic expected answers independently, run the real pipeline, record variance and obtain Founder/accountant review before closing SF-P04, FI-P03 or C-06. Separate unknown due dates, disclose absent controls, block mismatches and reject unsupported credit balances. Record production defects for separate approval. Follow root AGENTS.md for protected repositories, secrets, dependency approval and zero-spend restrictions.

Run pytest from backend with approved test-role URLs targeting local agentcloud_test, the Phase 2 suite separately under validation/phase2, then frontend typecheck, build and Node tests with installed locks. Record skips, warnings, SHA and CI run. Separate commits by purpose and stop at draft PR review.

## Future acceptance

| B4 gate | Evidence required |
|---|---|
| SF-P01 | Clean 0008-to-head migration and exact preservation after refused downgrade |
| SF-P03 | Independent mid-calculation session revocation for the Business Brief |
| BA-P01 | Actual file chooser, template download and upload/error recovery |
| BA-P03 | Clipboard, downloaded bytes and print parity including lineage and authorization |
| BA-P04 | Deterministic disconnects at parse, persistence, transaction and post-commit boundaries |
| BA-P05 | History pagination, keyboard/focus, announcements, print layout and archived-workspace rejection |

B4 follows B1 review and separate authorization. BA-P02 live revocation/network behavior and proxy-specific BA-P04 remain open. B3 encrypted disposable restore requires separate approval of tooling, keys, privileges and cleanup. B2 is deferred. External identity, SMTP, deployed RLS, residency, TLS, monitoring, off-box recovery and final go/no-go require staging evidence and Founder decisions. See the merged browser matrix (Report 15) and PR #33 Reports 21, 23 and 36.
