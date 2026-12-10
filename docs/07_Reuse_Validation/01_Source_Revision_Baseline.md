# Source Revision Baseline

## Primary repository

`jayamurli1954/SanMitra-AgentCloud` — local working branch `phase2/targeted-reuse-validation`; based on fetched `origin/main` commit `d6fda1d7c3f21d23443b5066d36ceffd935f185e`, the merge commit for Phase 1 PR #1. Phase 2 files are local working-tree changes pending review/PR.

## Reference repositories

| Repository | Exact source revision used | Access and boundary |
|---|---|---|
| `jayamurli1954/sanmitra_unified-Next` | `d1c8eb6a4336dd15c1a131f66c3debbdfad4a3e3` | Read through connected GitHub source tools at pinned SHA. Public remote snapshot only; local worktree not accessed. |
| `jayamurli1954/SSDV` | `b488475cb47e29da1092712e6c3ded3004e18db0` | Read through connected GitHub source tools at pinned SHA. Public remote snapshot only; local worktree not accessed. |

GitHub connector access to source files and tree metadata was confirmed. No Codex Cloud task or Cloud environment inspection capability was available; Cloud mounts/access are **not verified**. The GitHub read path does not prove Cloud access.

## Focused source paths inspected

**Unified:**
- `app/modules/office_ai/agents/sources/upload.py`
- `app/modules/office_ai/agents/snapshot.py`
- `app/modules/office_ai/agents/morning_brief.py`
- `app/modules/office_ai/agents/runtime.py`
- `app/modules/office_ai/agents_router.py`
- `app/modules/office_ai/agents/store.py`
- `app/core/modules/dependencies.py`
- `app/modules/business/financial_health.py`
- `app/modules/business/allocation_service.py`
- `app/core/billing/pricing.py`

**SSDV:**
- `src/ssdv/mis/kpis.py`
- `src/ssdv/mis/forecast.py`
- `src/ssdv/cash/aging.py`

Remote test path/name inventory (not executed): unified `tests/test_office_ai_agents.py` (template/snapshot/brief/runtime cases), `tests/test_financial_health.py`, `tests/test_cash_flow_forecast.py`, `tests/test_payment_allocation.py`, `tests/test_office_ai_phase1.py`, `tests/test_office_ai_phase2.py`; SSDV `tests/test_mis.py`, `tests/test_cash.py`, `tests/test_officemitra.py`, `tests/test_runway.py`, `tests/test_quality.py`.

## Protected local state

Neither reference local worktree nor its uncommitted changes were read or altered. Phase 2 synthetic files are confined to AgentCloud `validation/phase2/`; documentation is under `docs/07_Reuse_Validation/`.
