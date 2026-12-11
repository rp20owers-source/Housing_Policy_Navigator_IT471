# Archive: the team's earlier prototype

`teammate_prototype/` is the team's first working prototype of the Housing Policy Navigator (prepared with OpenAI
Codex and ChatGPT, dated 9 December 2026). It is kept here unchanged so the project history is complete. It is **not**
part of the final pipeline: `run_pipeline.py`, the tests and the dashboard never read or run it.

## Why the final project does not use it directly

| Prototype | Approved proposal and final project |
|---|---|
| SQLite database of policy snapshots | DuckDB data warehouse (fact constellation of real eviction, court-outcome and Census data) |
| 20 fictional (synthetic) question events for its BI reports | Real Massachusetts eviction filings 2021-2025, court outcomes 2018-2024 and ACS 2020-2024 data |
| Optional OpenAI model | Claude through LangChain (`langchain-anthropic`) |
| Topics: security deposits, repairs, rental assistance | Research question on eviction filing patterns and housing affordability, plus an eviction-law assistant |

## What was carried into the final project

See `MERGE_NOTES.md` in this folder for the item-by-item record (which policy records became verified knowledge-base
sections, which evaluation questions were added, and which prototype reports were adapted to the warehouse).

## Running the prototype (optional)

It needs only the Python standard library: `python app.py` from `teammate_prototype/`, then open http://127.0.0.1:8765.
Its numbers come from fictional test events and must not be cited as findings.
