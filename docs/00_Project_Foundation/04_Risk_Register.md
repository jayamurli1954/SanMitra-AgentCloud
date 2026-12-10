# Risk Register

| ID | Risk | Level | Mitigation/evidence |
|---|---|---|---|
| R-01 | Existing functions may be coupled to product internals or schemas | High | Map contracts and dependencies |
| R-02 | SSDV local SQLite/desktop assumptions may not transfer to SaaS | High | Prove cloud execution/isolation separately |
| R-03 | Cross-tenant or CA-client data leakage | Critical | Negative/adversarial isolation tests |
| R-04 | Incorrect financial outputs or inconsistent formulas | Critical | Golden data, reconciliation invariants, regression |
| R-05 | AI invents explanations or figures | High | Grounding, numeric validation, adversarial evaluation |
| R-06 | Malformed, malicious, or incomplete imported files | High | Safe parsing, validation, quarantine, provenance |
| R-07 | Reference worktrees contain uncommitted work | High | Preserve baseline; never clean/stash/modify |
| R-08 | Local source may differ from GitHub baseline | High | Reconcile intended changes before cloud setup |
| R-09 | AgentCloud demand, pricing, support and unit economics unknown | High | Interviews/pilots; measure costs and retention |
| R-10 | Existing billing may not support independent agent entitlements | Medium-high | Trace plan-to-feature enforcement and edge cases |
| R-11 | Connector descriptions may be overstated as live APIs | Medium | Label transport and supported formats |
| R-12 | Data privacy/retention/provider terms unsuitable | High | Data-flow and vendor review, consent/deletion |
| R-13 | Solo-founder support/incident response may not scale | High | Limit pilot scope and define operating runbooks |
| R-14 | Draft pricing/budget interpreted as commitment | Medium | Mark proposal; require register approval |
