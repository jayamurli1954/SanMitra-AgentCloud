# Risk Register

| ID | Risk | Level | Phase 2 mitigation/evidence |
|---|---|---|---|
| R-01 | Existing functions are coupled to product schemas or infrastructure | High | Map contracts and direct dependencies; reference-only where standalone inputs do not match |
| R-02 | SSDV local SQLite/desktop assumptions do not transfer to SaaS | High | Keep SSDV as methodology reference; no local connector integration |
| R-03 | Cross-tenant or CA-client data leakage | Critical | Trace actual boundary; isolated PoC cannot prove hosted isolation |
| R-04 | Incorrect financial outputs or inconsistent formulas | Critical | Independent synthetic golden values and executed deterministic tests |
| R-05 | Model invents explanations or figures | High | Exclude AI narration from PoC |
| R-06 | Malformed, malicious or incomplete workbooks | High | Parser size/type/schema checks, malformed and missing-data fixtures |
| R-07 | Reference worktrees contain uncommitted work | High | Do not access or mutate local reference worktrees; inspect pinned GitHub snapshots only |
| R-08 | GitHub source differs from local uncommitted changes | High | Record exact remote SHAs; Cloud and local worktree parity remain unverified |
| R-09 | AgentCloud demand, pricing, support and unit economics unknown | High | Phase 2 technical evidence does not validate demand |
| R-10 | Existing billing does not support standalone AgentCloud entitlements | Medium-high | Defer commercial payment integration; document separate boundary |
| R-11 | Connector descriptions overstated as live APIs | Medium | Describe exact transport and export format; defer Tally connectivity |
| R-12 | Privacy, retention or provider terms unsuitable | High | No real data or model provider in Phase 2 |
| R-13 | Cloud task/repository mounts unavailable to this session | High | Use explicitly labeled local fallback; no Cloud access claims |
| R-14 | Currency, company identity and provenance absent in source workbook contract | High | Define additive adaptation and test missing/invalid values |
| R-15 | Open-item export lacks allocation history and credit-note semantics | High | Treat Pending amount as source-provided open balance; reject negatives and document limits |
