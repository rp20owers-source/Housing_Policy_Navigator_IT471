# IT471 Requirements Checklist

**Housing Policy Navigator: AI-Powered Housing Information and Data Analytics**
Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan

This checklist maps every requirement in the course's *IT471 Project Overview* and every item in our approved project proposal to where it is covered. "Report" means `docs/IT471_Housing_Policy_Navigator_Final_Report.pdf`; "app" means the Streamlit dashboard (`START_APP.cmd`). Last checked 11 December 2026.

## 1. Project Overview: general expectations

| Expectation | How the project meets it | Evidence |
|---|---|---|
| Meaningful connection to data warehousing, BI, data-driven decision-making, SQL, Python and AI agents | DuckDB fact-constellation warehouse (11 fact tables, 6 conformed dimensions) built by a Python ETL; 19 SQL analysis queries and a multivariable model; Streamlit/Plotly BI dashboard; LangChain assistant with Claude; findings turned into decisions | Report sections 3-8; `etl/`, `sql/`, `app/` |
| Show that the work relates to data warehousing and business intelligence | Fact constellation (filings, court outcomes, affordability) with conformed dimensions, a bus matrix, declared grains, foreign keys and views; dashboard answers business questions from the warehouse | Report section 3 (Figures 1-2), section 6; app tabs *Community explorer*, *Affordability & evictions*, *Trends & causes*, *Court outcomes & long run* |
| An AI/ML project must not be only a model: show how data is stored, prepared, retrieved and used for business decisions | Policy sections are stored in the warehouse, verified word-for-word (rule R9), retrieved by a LangChain retriever plus one parameterised SQL query, and used for renters' answers and for usage BI | Report section 5.3; `app/assistant.py`; `etl/transform.py` (R9); app *Ask the Navigator* (usage panel) |
| Project track | Track 3, Generative AI and Agentic BI (Python, LangChain, DuckDB, LLM API), built on a track 1 warehouse and BI dashboard | Report title page and section 5.2; `README.md` |
| Free tools | Python, DuckDB, Streamlit, Plotly and LangChain are free and open source. The Claude API is optional; without it the assistant answers from the verified sources, so everything runs at no cost | Report section 5 (Cost row); `requirements.txt` |

## 2. Project Overview: the eight required components

| # | Requirement | Where it is covered | Evidence you can show |
|---|---|---|---|
| 1 | **Problem statement** - identify the business problem and explain its importance | Report section 1 | Problem for renters (laws hard to understand without a lawyer) and for organizations (limited budgets, need to know where filings are concentrated); stakeholder/decision table |
| 2 | **Dataset** from Kaggle, a government open-data portal, BigQuery or another credible source | Report section 2 and References | Massachusetts Trial Court MassCourts records (filings 2021-2025 and outcome reports 2018-2024, compiled by MassLandlords), an independent Jan-Jun 2022 Trial Court dataset, the Trial Court's published statewide totals (benchmark), U.S. Census ACS 2020-2024 (10 tables), three Mass.gov tenant guides, Massachusetts General Laws, City of Boston, HUD. Raw files with URL, time, size and SHA-256 in `data/raw/extract_manifest.json` and `data/raw/policy/massgov_capture_manifest.json` |
| 3 | **Data architecture** - explain the warehouse; include an ER diagram, star schema or pipeline diagram | Report section 3 | `docs/figures/architecture.png` (pipeline, Figure 1), `docs/figures/star_schema.png` (fact constellation, Figure 2), table of grains and row counts; DDL in `sql/schema.sql`; every column in `docs/Data_Dictionary.md` |
| 4 | **Data preparation** - demonstrate cleaning, transformation and integration | Report section 4 | Rules R1-R12 labelled *cleaning* (R2-R3, R5-R6), *transformation* (R1, R8, R10-R12), *integration* (R4-R5) and *validation* (R7, R9, R10, R12) in `etl/transform.py`; 188-name place crosswalk `data/reference/place_to_town_crosswalk.csv`; reconciliation tables (filings and outcome reports); `data/processed/data_quality_report.json` and `data/processed/load_validation.json`; app *Data quality & sources* tab |
| 5 | **Implementation** with at least one relevant technology (SQL, Python, R, BigQuery, Power BI, AI framework) | Report section 5 | Python (`etl/`, `analysis/`), SQL and DuckDB (`sql/`), Streamlit and Plotly (`app/streamlit_app.py`), LangChain with Claude (`app/assistant.py`); 120 automated tests in `tests/` |
| 6 | **Analysis** - answer at least three meaningful business questions using data | Report sections 6-7 | Eight business questions (Q1 highest filing rates and concentration; Q2 link to affordability, with a cross-validated multivariable model; Q3 trend and counties; Q4 causes; Q7 case outcomes; Q8 legal representation and judgments; Q9 change since 2018-19; Q10 rental vacancy), each tied to a decision, plus three data-quality questions (Q5-Q6, and Q11 knowledge-base coverage); 19 SQL files in `sql/analysis/` |
| 7 | **Results** - queries, visualizations, reports, predictions or AI-generated summaries | Report section 7 | Query results in `results/*.csv`; model predictions for every town (`results/q2d_model_towns.csv`); Figures 3-11 (`results/figures/`); app screenshots (Figures 12-14); AI assistant answers and a 42-question evaluation (`results/assistant_evaluation.csv`: 42/42; held-out 11/12 before tuning; 18 questions from the teammate's prototype, 15/18 on their first run and 18/18 after decision D28) |
| 8 | **Conclusions** - how the findings support business decisions | Report section 8 | Answer to the research question; six decisions (target by rate and volume, lead with rental assistance, use renter income to prioritise, fund tenant legal help, plan for about 38,000 filings a year and watch the suburbs, improve public data); limitations and future work |

## 3. Approved proposal

| Proposal item | Approved text (summary) | Final project | Match |
|---|---|---|---|
| Team | Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan | Same names on the report title page, proposal, README, demo guide and app sidebar | Yes |
| Project topic | Housing Policy Navigator: AI-Powered Housing Information and Data Analytics - a tool to understand Massachusetts eviction policies while using a data warehouse to examine housing and eviction trends | Same title on the report, proposal and README (the app header shows the name and subtitle); the assistant explains eviction law and the warehouse examines trends | Yes |
| Business problem | People facing eviction find housing laws hard to understand, especially without a lawyer; an AI assistant explains verified information in plain language | Report section 1; the assistant answers at about an eighth-grade level from verified excerpts, with citations | Yes |
| Research question | How do eviction filing patterns differ across Massachusetts communities, and how are they related to housing affordability? | Word for word on the report title page and in section 1 (answered in section 8), the README and the app's Overview tab | Yes |
| Technologies | Python; SQL and DuckDB; Streamlit and Plotly; LangChain with an LLM API, grounded in official housing resources | All used as proposed (LLM API: Claude through `langchain-anthropic`) | Yes |
| Data sources | Trial Court eviction statistics; Census ACS housing cost and income; official housing policy information from Mass.gov | Trial Court MassCourts records (town level via the MassLandlords compilation, validated against an independent 2022 Trial Court dataset, r = 0.992, and the Trial Court's statewide totals, within 3.1%); ACS 2020-2024; Mass.gov tenant guides plus the General Laws they summarise | Yes - how each source was obtained is explained in report section 2; the instructor accepted the MassLandlords compilation as the Trial Court source (9 December 2026) |

`docs/IT471_Project_Proposal.pdf` reproduces the approved proposal word for word (checked against the annotated copy; no instructor comments were found in it).

## 4. What is submitted

| File or folder | Contents |
|---|---|
| `docs/IT471_Housing_Policy_Navigator_Final_Report.pdf` / `.docx` | Final report (components 1-8, references, appendices A-C) |
| `docs/IT471_Project_Proposal.pdf` / `.docx` | Approved proposal |
| `docs/Demo_Guide.md` | 8-minute demo script |
| `docs/IT471_Housing_Policy_Navigator_Slides.pptx` | 14-slide presentation with speaker notes and a presenter for each slide (every number comes from `results/`) |
| `docs/Team_Contributions.md`, `docs/IT471_Team_Contributions.pdf` / `.docx` | Who led each part of the project, who helped, and who presents each slide, with a sign-off line for each member (the PDF and Word files are the same page, ready to print or submit) |
| `docs/Requirements_Checklist.md` | This checklist |
| `docs/Data_Dictionary.md` | Every table and column (generated from the warehouse) |
| `docs/AI_Use_and_Decision_Log.md` | AI tools used, decisions D1-D29, summary review, items for the team |
| `README.md`, `START_APP.cmd`, `requirements.txt` | How to install and run |
| `app/`, `etl/`, `sql/`, `analysis/`, `run_pipeline.py`, `tests/` | Source code, SQL and tests |
| `data/`, `warehouse/`, `results/` | Raw snapshots, reference files, processed data, the DuckDB warehouse, query results and charts |
| `archive/` | The team's earlier prototype, unchanged, with `MERGE_NOTES.md` on what was carried over (not run by the pipeline) |

The ZIP was checked by extracting it into an empty folder, installing the requirements in a new Python environment, running `run_pipeline.py --test` (identical results, 42/42 evaluation, 120 tests passing) and starting the app with `START_APP.cmd`.

## 5. Open items for the team

These are not gaps in the guidelines, but the team should finish them before submitting:

- [x] Review the plain-language policy summaries: all 21 were checked against the statutes, 12 corrected, c.186 s.31 added, and marked `reviewed_and_accepted` (decision D21, 9 December 2026); the 9 sections added from the teammate's prototype were written from the official text and checked the same way (decision D26, 10 December 2026).
- [ ] Run the live Claude check: sign in with `ant auth login` (or set `ANTHROPIC_API_KEY`), then `python analysis/evaluate_assistant.py --llm` (about 35 API calls; writes `results/assistant_evaluation_llm.csv` and `results/assistant_llm_answers.md`). Only a team member can do this, because it needs their own credentials.
- [x] The instructor accepted the MassLandlords compilation of Trial Court records as the proposal's "Trial Court statistics" (decision D2, 9 December 2026).
- [x] The Project Overview does not mention a presentation or a team-contributions table, so both are prepared in case they are wanted: `docs/IT471_Housing_Policy_Navigator_Slides.pptx` (14 slides, speaker notes) and `docs/Team_Contributions.md`.
- [ ] Each member checks their row in `docs/Team_Contributions.md` and ticks the sign-off (the split was drafted on 11 December 2026 at a team member's request).
- [ ] Rehearse the demo and read the report so every member can explain each section.
- [ ] Check the Canvas assignment for accepted file types, size limits and whether one member submits for the whole group (the Project Overview does not say).
