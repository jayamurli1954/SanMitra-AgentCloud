# Phase 2 Correction Register and Phase 3 Gates

**Status:** Requirements carried forward; not all resolved in Phase 3A.
**Purpose:** Keep the PoC's historical evidence intact while preventing known limitations from silently becoming product behavior.

| ID | Phase 2 finding | Correction / future acceptance rule | Gate | Phase 3A disposition |
|---|---|---|---|---|
| C-01 | PoC aged missing-due-date receivable/payable rows from bill date, placing them in overdue totals/buckets | Classify as `Due Date Unknown`; keep count and value in a separate disclosed category; exclude from confirmed overdue amounts and aging buckets; test boundary dates | 3D | Recorded as mandatory; no financial engine implemented |
| C-02 | PoC control totals were available and tied; optional or absent control totals were not fully classified | Status must distinguish supplied/reconciled, supplied/mismatch, and unavailable/not independently reconciled; mismatch blocks report; absent controls are a coverage limitation and cannot be labeled matched | 3C/3D | Recorded as mandatory; no control-total behavior implemented |
| C-03 | Negative pending amounts and credit/advance/overpayment semantics remain unresolved | Do not silently discard or net them. Until approved semantics exist, reject them as unsupported or segregate as explicit review exceptions; define separate accounting treatment before inclusion | 3C/3D | Recorded as mandatory; no ingestion/calculation implemented |
| C-04 | XLSX parser contract does not establish robust hostile-file limits | Verify signature/type, compressed and expanded size, ZIP/XML expansion ratio, sheet/row/column/cell limits, formulas/cached values, links/embedded content, time/memory limits, temp cleanup, safe errors, and no partial report on failure | 3C | Recorded as mandatory; no upload/parser implemented |
| C-05 | Business Brief Markdown has mojibake in currency, arrows, and range glyphs | Correct the characters without changing historical PoC figures or calculation claims; preserve a documented amendment | Phase 3A docs | Corrected in `docs/07_Reuse_Validation/09_Business_Brief_Proof_of_Concept.md`; figures and fallback behavior preserved |
| C-06 | PoC result 21/21 tests is isolated synthetic evidence only | Preserve as PoC evidence; do not label production readiness. Reference suites not run; cloud mounts not confirmed; no tenant isolation proof | All phases | Reaffirmed in root guides and report |

## Business Brief amendment record

Amendment A to Document 09 fixes text encoding artifacts only: garbled currency symbols, dash/range marks, and arrow symbols are restored to UTF-8. No input, amount, classification, source-row link, or formula is changed. The historical report continues to describe the original PoC behavior of aging its missing-due-date rows from bill date. That behavior is explicitly superseded for future product acceptance by C-01; this amendment does not retroactively make the PoC results compliant with the corrected rule.

## Closure evidence required later

Each correction remains open until named implementation and tests demonstrate it against independently authored synthetic golden fixtures. Do not close a correction based only on updated wording or passing the existing 21-test PoC suite.
