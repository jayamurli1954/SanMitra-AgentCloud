# SanMitra AgentCloud Plans

Phase 0 foundation and Phase 1 product/architecture planning are complete and accepted. **Phase 2 targeted reuse validation is complete for review** on `phase2/targeted-reuse-validation`; draft PR #2 is open and unmerged. Phase 3 implementation remains gated on founder review of the Phase 2 report and a separate approval.

| Phase | Objective | Exit condition |
|---|---|---|
| 0 Foundation | Context, evidence baseline, governance, risks, decisions, reuse plan, cloud readiness | Complete |
| 1 Product definition | Master PRD, CFO MVP scope, architecture draft, reuse matrix | Accepted; PR #1 merged |
| 2 Targeted validation | Confirm source contracts, workbook adaptation, synthetic calculations, security dependencies | Evidence report and proposed vertical slice reviewed by founder |
| 3 CFO Agent vertical slice | Implement only after separate approval | Approved requirements and acceptance evidence pass |
| 4 Customer portal and Business Brief | Build approved commercial functions | Security, entitlement, usability gates pass |
| 5 Security and acceptance | Financial accuracy, isolation, privacy, backup, cost and incident controls | Required evidence passes |
| 6 Staging and pilots | Controlled design-partner evaluation | Founder accepts pilot evidence |
| 7 Commercial launch | Launch after commercial and operational approval | Demand and support economics reviewed |

Phase 2 code is limited to isolated synthetic validation under `validation/phase2/`. It does not authorize production application code, source-repository changes, dependency installation, deployments, or production access. Codex Cloud mounts remain unverified in this session.
