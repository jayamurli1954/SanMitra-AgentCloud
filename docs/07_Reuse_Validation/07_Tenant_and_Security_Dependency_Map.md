# Tenant and Security Dependency Map

## Existing OfficeMitra path (source verified at unified `d1c8eb6a4336dd15c1a131f66c3debbdfad4a3e3`)

1. FastAPI router routes are guarded by `require_enabled_module_feature("office_ai", "agents")`. The dependency uses the existing authenticated current-user context, takes trusted `tenant_id` and `app_key`, loads the tenant and validates module/feature availability.
2. The router derives tenant and actor from dependency context. Request payload does not choose a tenant ID.
3. Workbook upload route reads bytes under the 5 MiB source limit, parses and normalizes a snapshot, then calls `store.save_uploaded_snapshot(tenant_id, snapshot, filename, actor)`.
4. Store persists to Mongo through shared collection access. Uploaded snapshot lookup/update is keyed by `tenant_id`; one current uploaded snapshot is stored per tenant. It is not separately keyed by company ID or workspace ID.
5. Runtime obtains config and snapshot by tenant; run and config storage include tenant_id and agent key. Worker/scheduled execution also consumes tenant-scoped configs and a session factory.
6. Runs/latest/output routes derive tenant from request dependency. This is source-level tracing only; no negative authorization tests were run here.

## Boundaries and gaps

| Concern | Existing evidence | AgentCloud gap / action before production |
|---|---|---|
| Authentication | Existing product current-user dependency | Select standalone AgentCloud identity/session boundary; do not assume mounted/reused auth |
| Feature authorization | OfficeMitra module + agents feature gate | Define AgentCloud entitlement separately and enforce API and job paths |
| Tenant | Trusted tenant derived server-side | Define tenant/workspace/account model and membership lifecycle |
| Company | Workbook route stores only by tenant; template lacks company ID | Add company/workspace binding; verify every report/import/job is scoped to a company |
| Storage | Mongo docs keyed by tenant for snapshot/config/run | Select AgentCloud persistence and object/temp storage; isolate queries and keys by tenant+company |
| Background work | Runtime/worker has tenant-scoped configs and run claim | Ensure queued work re-checks auth scope, revocation and company membership; idempotent retries |
| Report/export access | Router exposes latest run and run listings with tenant parameter | Trace output/download routes and enforce company scope; PoC has no service endpoint |
| Retention/deletion | No lifecycle/deletion proof established in this targeted review | Decide retention, deletion, backups, log retention and verification; implement and test before real data |
| File handling | 5 MiB cap and `openpyxl` load from bytes; `data_only=True` | Harden zip/XML parser against decompression/resource attacks; define temporary upload storage and malware policy |
| Audit/logging | Actor recorded on upload/config actions; runtime logging uses safe helper | Define audit-event coverage and ensure no payload/party/amounts in telemetry |
| Billing | Product price registry + Razorpay service for existing `app_key`s | New AgentCloud SKU/entitlements not present; deferred |

## Minimum proposed standalone boundary

Authenticate user; resolve an authorized company membership server-side; validate an AgentCloud-specific entitlement; enforce file limits and parser resource limits; write immutable import versions keyed by tenant/company; calculate only within that scope; persist report lineage and formula version; re-check scope on every read/download/job; audit actions without financial payload; enforce revocation; implement retention/deletion and backup policy. Require synthetic cross-tenant/company negative tests before pilot. This is a design proposal, not a validated security claim.

## Test status

`test_office_ai_agents.py` was identified and its relevant test names were inspected in the unified remote tree, but the suite was not executed. No test verifies cross-tenant/company reads, exports, caches or queued jobs in this Phase 2 session. The isolated PoC has no auth, database, user or tenant service; it proves no tenant isolation.
