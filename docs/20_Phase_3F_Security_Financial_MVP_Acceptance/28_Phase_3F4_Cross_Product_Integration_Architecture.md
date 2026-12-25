# Phase 3F.4.1 — Future Cross-Product Integration Architecture (Post-MVP Planning Only)

- **Status:** `proposed` (architecture planning only — **zero cross-product code or Regulatory Intelligence Engine implemented**)
- **Date:** 15 December 2026
- **Scope Rule:** Standalone Excel `.xlsx` workbook ingestion **always remains available** for Tally, Zoho, SAP, QuickBooks, and non-SanMitra customers.

---

## 1. Strategic Ecosystem Vision

SanMitra AgentCloud serves as the **independent, deterministic financial and business intelligence layer** across the SanMitra ecosystem — **not** by merging databases or bypassing tenant isolation, but via **explicitly authorized, read-only, auditable API connectors** with independent AgentCloud subscriptions and entitlements.

```mermaid
flowchart LR
  subgraph Sources["Authoritative Source Products (Read-Only Connectors)"]
    MB["MitraBooks ERP"]
    SSDV["OfficeMitra SSDV"]
    GM["GruhaMitra"]
    MM["MandirMitra"]
    LM["LegalMitra (Future Reg. Intel)"]
    XLSX["Standalone Excel (.xlsx) Upload"]
  end

  subgraph Gate["Explicit Consent & Contract Boundary"]
    Auth["Customer Authorization + Tenant Mapping + Audit Log"]
  end

  subgraph AC["SanMitra AgentCloud (Independent Core)"]
    Ing["Hardened Normalization & Reconciliation"]
    DB["Dedicated AgentCloud PG (9 FORCE RLS, 13 Finite Checks)"]
    CFO["Deterministic CFO Engine & Business Brief"]
    Ent["Independent Product Entitlements"]
  end

  MB --> Auth
  SSDV --> Auth
  GM --> Auth
  MM --> Auth
  XLSX --> Ing
  Auth --> Ing
  Ing --> DB
  DB --> CFO
  Ent --> CFO
  CFO --> LM
```

---

## 2. Mandatory Guardrails for Every Future Product Connector

| Guardrail | Requirement |
|---|---|
| **Explicit Customer Authorization** | Opt-in workspace owner consent in both the source product and AgentCloud (revocable anytime). |
| **Strict Tenant Mapping** | Explicit 1:1 mapping (`source_product`, `source_tenant_id` ↔ `agentcloud_workspace_id`); zero implicit email/slug matching. |
| **Read-Only Access** | Source connectors may only read approved snapshot contracts; AgentCloud never writes back into MitraBooks/GruhaMitra/MandirMitra/LegalMitra ledgers. |
| **No Shared Application Tables** | Source products keep their own databases/credentials; AgentCloud stores normalized analytical snapshots only inside its own `FORCE RLS`-protected DB. |
| **Independent Entitlements** | Having an active MitraBooks/LegalMitra/GruhaMitra/MandirMitra account **never** grants automatic AgentCloud CFO Agent access. |
| **Mandatory Reconciliation & Lineage** | Every connector-fed snapshot passes the exact same reconciliation, unknown due-date exclusion, unsupported transaction policy, and `RI-MVP-01` advisory guardrails as Excel uploads. |
| **Auditable Sync Trail** | Every pull records actor/consent ref, source snapshot timestamp, checksum, row counts, and reconciliation status in `audit_events`. |

## 3. Target Product Use Cases (Post-MVP Roadmap)

- **MitraBooks ERP:** Direct read-only AR/AP/cash snapshot pull (eliminates manual Excel export while preserving deterministic reconciliation).
- **OfficeMitra SSDV:** Structured trial-balance/aging handoff for desktop customers adopting cloud briefs.
- **GruhaMitra:** Housing-society maintenance receivables, vendor payables, and fund-position intelligence (requires separate society-accounting contract).
- **MandirMitra:** Donation inflow vs expenditure summary and statutory-disclosure readiness (requires separate trust/non-profit contract).
- **LegalMitra:** Future consumer of the separately proposed **Shared Financial & Regulatory Intelligence Engine** (docs-only under `docs/21_Post_MVP_Financial_Regulatory_Intelligence/`).
