# Merge notes: teammate prototype into the final project (10 December 2026)

Decision D26 in `docs/AI_Use_and_Decision_Log.md` summarises this merge. This file records it item by item.

## Policy records (`teammate_prototype/data/policies.json`, 15 records)

The prototype's records were paraphrases, so none was copied. Where a record added something, a new section was
written from the saved official page and accepted only after its excerpt passed rule R9 (found word for word) and
its summary was checked against the source (decision log section 4c).

| Prototype record | Decision | Section in the final knowledge base |
|---|---|---|
| DEPOSIT-RECEIPT | New | MGL-186-15B-RECEIPT |
| DEPOSIT-CONDITION | New | MGL-186-15B-CONDITION |
| DEPOSIT-BANK | Overlap: adds the bank account and receipt rules | MGL-186-15B-ACCOUNT |
| DEPOSIT-RETURN | Already covered | MGL-186-15B-RETURN |
| DEPOSIT-DEDUCTIONS | Overlap: adds "no deduction for damage listed at move-in" | MGL-186-15B-DEDUCT (allowed deductions stay in MASSGOV-DEPOSIT-DEDUCT) |
| DEPOSIT-LIMIT | New | MGL-186-15B-LIMIT |
| REPAIRS-WRITTEN | New (new `repairs` topic) | REF-BOS-REPAIRS |
| REPAIRS-311 | New (new `repairs` topic) | REF-BOS-311 (page downloaded 10 December 2026) |
| REPAIRS-NOTICE | Not added: source is a Mass.gov PDF (AG 2022 report) that refuses scripted downloads | - |
| REPAIRS-INSPECTION | Not added: source is a Mass.gov PDF (DPH notice) that refuses scripted downloads | - |
| RAFT-START | Already covered | MASSGOV-RAFT-APPLY |
| RAFT-STATUS | Overlap: adds checking status, review and denials | MASSGOV-RAFT-STATUS |
| RAFT-DOCS | Already covered | MASSGOV-RAFT-APPLY |
| BOSTON-EVICTION | Already covered | REF-BOS-OHS |
| BOSTON-SHELTER | New | REF-BOS-SHELTER (page downloaded 10 December 2026) |

## Test questions (`teammate_prototype/evaluation/cases.json`, 20 cases)

18 became the `teammate` group (T01-T20) in `data/reference/assistant_eval_questions.csv`. P06 and P07 were dropped
because they need the statewide repairs sources above. G03 and S03 were reworded only to name Boston, because the
prototype used a Massachusetts/Boston selector that our assistant does not have.

- First run (before any fix): 15/18 (`results/assistant_evaluation_teammate_initial_run.csv`).
- T13 and T20 failed because we had mistranslated the prototype's expected answers. The prototype expected the
  Boston shelter list and Boston's eviction-help referral, and the assistant gave both, so the expectations were
  corrected.
- T12 ("Can I add a roommate to my lease without the landlord's permission?") was a real retrieval failure. Two quick
  fixes each broke other questions; it was then fixed by changing two general keyword-matching rules (decision D28 in
  `docs/AI_Use_and_Decision_Log.md`), and all 18 teammate questions now pass.

## SQL reports (`teammate_prototype/sql/`)

| Prototype query | Decision |
|---|---|
| `coverage.sql` | Adapted to the DuckDB warehouse as `sql/analysis/q11_knowledge_base_coverage.sql` (shown on the dashboard's Data quality & sources tab) |
| `abstentions.sql`, `source_support.sql` | Not adapted: they report on fictional question events. The idea of grading citation support separately is in the report's future work |

## Not carried over

- The SQLite schema, the custom web server and the optional OpenAI mode. The approved proposal names DuckDB,
  Streamlit and LangChain, and the project uses Claude.
- The 20 fictional question events and every figure computed from them.
- The prototype's report title, its byline ("Hamid Vahidi and project team") and its ChatGPT Project instructions.
