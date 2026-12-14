# Proposed Post-MVP Module — Creditor Liability Intelligence

**Status:** **Proposed future enhancement** (NOT current MVP or Phase 3F implementation scope).

## 1. Proposed Internal Review Rules
*The 365-day and three-year thresholds below are proposed internal management review triggers, **not** statutory deemed-income thresholds.*

| Rule ID | Financial / Documentary Trigger | Proposed Management Action |
|---|---|---|
| **CLI-001** | Outstanding payable beyond 365 days | Recommend creditor reconciliation |
| **CLI-002** | Outstanding payable beyond 3 years | Enhanced liability review |
| **CLI-003** | Subsequent payment identified | Record potential evidence of continuing obligation |
| **CLI-004** | Creditor confirmation unavailable | Flag evidence gap |
| **CLI-005** | Waiver or settlement identified | Refer for accounting and tax review |
| **CLI-006** | Liability written back in books | Examine potential tax implications |
| **CLI-007** | Original tax deduction unknown | Request historical tax records |
| **CLI-008** | Insufficient evidence | No automatic tax determination |

## 2. Additional Data Requirements (Future Integration)
Historical creditor ledgers, original invoices, contracts, creditor balance confirmations, subsequent payments, settlement agreements, waiver/remission documents, write-back journals, dispute/litigation status, historical tax deduction records, relevant tax year & jurisdiction, and professional review/approval.

Future read-only integration candidates: **MitraBooks ERP** and **OfficeMitra AI** *(reference repositories remain strictly read-only)*.

## 3. Illustrative CFO Advisory (Synthetic Example)
Given **₹50 lakh** total trade payables with **₹20 lakh** outstanding > 3 years:
- **Conventional dashboard:** Shows aging bucket only.
- **Future SanMitra CFO Agent:** Identifies ₹20 lakh exposure, explains that aging alone does not establish cessation, cites verified applicable authority, recommends creditor reconciliation & evidence collection, lists missing evidence, and refers tax determination to a qualified professional.
- **Prohibited:** Automatically treating ₹20 lakh as taxable income or proposing/posting an accounting write-back.
