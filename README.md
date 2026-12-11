# Housing Policy Navigator: AI-Powered Housing Information and Data Analytics

**IT471 final project** · Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan
**Track:** Generative AI and Agentic Business Intelligence (Python, LangChain, DuckDB, LLM API), built on a traditional data warehouse and BI dashboard

A tool that helps people understand Massachusetts eviction policies, combined with a data warehouse that examines housing and eviction trends.

**Research question:** *How do eviction filing patterns differ across Massachusetts communities, and how are they related to housing affordability?*

**IT471 requirements:** `docs/Requirements_Checklist.md` maps every item in the Project Overview and our approved proposal to where it is covered (also Appendix C of the report).

| Part | What it does | Technology |
|---|---|---|
| ETL pipeline | Downloads, cleans, standardises and integrates eviction filings (2021-2025), court outcomes and town filing histories (2018-2024), Census housing-cost, income, poverty, vacancy and housing-stock data, and official law text | Python, pandas |
| Data warehouse | Fact constellation: 6 conformed dimensions, 11 fact tables in three subject areas (filings, court outcomes, affordability) and 3 analytical views | SQL, DuckDB |
| BI dashboard | Answers 8 business questions with interactive charts, plus data-quality checks | Streamlit, Plotly |
| AI assistant | Explains eviction law in plain language using only verified official excerpts stored in the warehouse, and adds a town's eviction statistics | LangChain + Claude (LLM API) |

---

## Quick start (Windows)

1. Install **Python 3.10 or newer** (python.org), ticking "Add Python to PATH".
2. Unzip the project and double-click **`START_APP.cmd`**.
   The first run creates a virtual environment and installs `requirements.txt` (needs internet once).
3. The dashboard opens at **http://localhost:8501**.

The warehouse is included, so the app runs immediately. The AI assistant works **without any API key**: it then assembles answers directly from the verified sources ("verified sources only" mode).

### Manual start (any OS)

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run_pipeline.py --test     # optional: rebuild everything from data/raw and run the tests
streamlit run app/streamlit_app.py
```

### Optional: turn on Claude for the assistant

Claude writes friendlier answers from the same verified sources. Use any one of:

- run `ant auth login` once (Anthropic CLI browser sign-in), **or**
- set the environment variable `ANTHROPIC_API_KEY`, **or**
- paste a key into the sidebar field (kept in the browser session's memory only, never saved to disk).

Then switch on **Use Claude for answers** in the sidebar. The default model is `claude-opus-5-5`. API usage is billed to the key's account. If the model is unavailable or declines, the app falls back to the verified-sources answer automatically.

---

## Rebuilding the data

```
python run_pipeline.py              # transform -> load -> analysis -> assistant evaluation -> diagrams -> data dictionary
python run_pipeline.py --download   # first re-download every raw source (needs internet)
python run_pipeline.py --test       # also run the 120 automated tests
```

| Step | Script | Output |
|---|---|---|
| Extract | `etl/extract.py` | `data/raw/` snapshots + `extract_manifest.json` (URL, time, size, SHA-256) |
| Transform | `etl/transform.py` | `data/processed/*.csv`, `data_quality_report.json` (rules R1-R12) |
| Load | `etl/load.py` + `sql/schema.sql` | `warehouse/housing_navigator.duckdb`, `load_validation.json` |
| Analyse | `analysis/run_analysis.py` + `sql/analysis/*.sql` (+ `analysis/affordability_model.py` for Q2d) | `results/*.csv`, `results/figures/*.png`, `results/key_findings.json` |
| Evaluate AI | `analysis/evaluate_assistant.py` | `results/assistant_evaluation.csv` |
| Diagrams | `analysis/make_diagrams.py` | `docs/figures/architecture.png`, `star_schema.png` |
| Data dictionary | `analysis/make_data_dictionary.py` | `docs/Data_Dictionary.md` (every table and column, with grain and value ranges) |

## Business questions

| # | Question | SQL | Dashboard tab |
|---|---|---|---|
| Q1 | Which communities have the highest eviction filing rates, and how concentrated are filings? | `q1_*.sql` | Community explorer |
| Q2 | How are filing rates related to housing affordability (rent burden, renter income, poverty)? Includes a multivariable model of all measures together (`analysis/affordability_model.py`) | `q2_*.sql`, `q2d_model_data.sql` | Affordability & evictions |
| Q3 | How have filings changed from 2021 to 2025, and which counties have the highest rates? | `q3_*.sql` | Trends & causes |
| Q4 | Why are evictions filed (non-payment vs. fault vs. no-fault)? | `q4_*.sql` | Trends & causes |
| Q7 | How do eviction cases end (mediated, dismissed, defaulted, heard), by cause? | `q7_*.sql` | Court outcomes & long run |
| Q8 | Who has a lawyer, and how large are money judgments? | `q8_*.sql` | Court outcomes & long run |
| Q9 | Are filings above or below 2018-19 levels, by county and town? | `q9_*.sql` | Court outcomes & long run |
| Q10 | Are filing rates related to rental vacancy? | `q10_*.sql` | Court outcomes & long run |
| Q5-Q6 | Do the sources agree, and what could not be assigned to a town? | `q5_*.sql`, `q6_*.sql` | Data quality & sources |
| Q11 | Which topics does the assistant's verified knowledge base cover, and where are the gaps? | `q11_*.sql` | Data quality & sources |

## Data sources

| Source | Publisher | Used for |
|---|---|---|
| Eviction filings by municipality, county and cause, 2021-2025 ([example page](https://masslandlords.net/policy/eviction-data/filings-year-ending-2025-12-31/)) | Massachusetts Trial Court MassCourts summary-process records, compiled and published by MassLandlords | Fact tables for filings |
| Eviction case outcomes, representation, money judgments and town filings, 2018-2024 ([example page](https://masslandlords.net/policy/eviction-data/outcomes-2024/)) | Same MassCourts records, MassLandlords annual outcome reports | Fact tables for outcomes and the long-run town history |
| Eviction filings by municipality, Jan-Jun 2022 ([dataset](https://datawrapper.dwcdn.net/azEC6/2/dataset.csv)) | Published Datawrapper dataset (chart azEC6), "Source: Massachusetts Trial Court", towns interpolated from ZIP codes | Independent cross-check |
| ACS 2020-2024 5-year tables B01003, B25002, B25003, B25004, B25032, B25036, B25064, B25070, B25071, B25119, B17001, B19013 ([API](https://api.censusreporter.org/)) | U.S. Census Bureau, via Census Reporter (the Census Bureau API has required a free key since May 2026) | Renters, rent, income, rent burden, poverty, vacancy, housing stock (building size and age) |
| Mass.gov tenant guides: [Tenants' guide to eviction](https://www.mass.gov/info-details/tenants-guide-to-eviction), [Apply for RAFT](https://www.mass.gov/how-to/apply-for-raft-emergency-help-for-housing-costs), [Security deposits and last month's rent](https://www.mass.gov/info-details/security-deposits-and-last-months-rent) | Executive Office of Housing and Livable Communities (Mass.gov) | AI assistant knowledge base (5 sections) |
| Massachusetts General Laws c.186 s.11, 12, 14, 15B, 18, 31 and c.239 s.1, 8A, 9, 15 ([malegislature.gov](https://malegislature.gov/Laws/GeneralLaws)) | Massachusetts General Court | AI assistant knowledge base (19 sections) |
| Boston pages: Office of Housing Stability, [Renting in Boston](https://www.boston.gov/renting-boston), [Boston 311](https://www.boston.gov/departments/boston-311), [Help With Housing](https://www.boston.gov/help-housing); HUD Massachusetts page | City of Boston; U.S. HUD | Referral ("where to get help") and Boston repairs sections (6) |

Raw snapshots were retrieved on 7-10 December 2026 (each file's date is in `data/raw/extract_manifest.json`; Mass.gov pages on 8 December 2026) and are included in `data/raw/`. Mass.gov refuses scripted downloads (HTTP 403), so its three pages were captured in a web browser. Their SHA-256 hashes are recorded in `data/raw/policy/massgov_capture_manifest.json` and checked by the extract step and the tests. See the report for why the town-level Trial Court counts come from the MassLandlords compilation.

## Project layout

```
app/            streamlit_app.py (dashboard), assistant.py (LangChain assistant)
.streamlit/     config.toml (no first-run email prompt, no usage statistics)
etl/            extract.py, transform.py, load.py
sql/            schema.sql (fact constellation), analysis/*.sql (19 queries: business questions and data-quality checks)
analysis/       run_analysis.py, affordability_model.py (Q2d), evaluate_assistant.py, make_diagrams.py, make_data_dictionary.py
data/raw/       downloaded source snapshots + manifest
data/reference/ place-to-town crosswalk, policy sections, evaluation questions
data/processed/ cleaned and integrated CSVs, quality and validation reports
warehouse/      housing_navigator.duckdb
results/        query results, figures, key findings, assistant evaluation
docs/           report, proposal, slides, requirements checklist, data dictionary, AI-use log, demo guide,
                team-contributions template, diagrams, app screenshots
tests/          pytest suite (warehouse integrity + assistant behaviour)
archive/        the team's earlier prototype, kept unchanged for the record (not run by the pipeline)
```

## Important limitations

- **Filings are not evictions.** A filing starts a court case; many end in agreements, dismissals or payment.
- **Location coverage.** Town and county counts include only filings whose location is given in the source: 75% in 2021, 80-81% in 2022-23, 92% in 2024, 95% in 2025. Town rates therefore use 2024-25, and county change is reported only for 2024-2025.
- **Compiled source.** Town-level counts are compiled from public court records by MassLandlords, a landlord association. They correlate at r = 0.992 (counts) and r = 0.879 (rates) with an independent Jan-Jun 2022 Trial Court dataset for 141 towns, and the statewide totals run 1.8-3.1% below the Trial Court's published counts.
- **Located filings only.** The statewide rate (34.5 per 1,000 renter households) counts filings that name a town; counting every filing gives about 36.8.
- **Census vintage.** ACS 2020-2024 is the latest release; the 2021-2025 estimates are expected in January 2027.
- **Correlation is not causation.** Town averages can hide differences between neighbourhoods and households.
- **Not legal advice.** The assistant gives general information from official sources. The 30 plain-language summaries were AI-drafted from the official text, then reviewed against it, corrected and accepted. Repairs are covered only for Boston so far.
- **Keyword retrieval.** The assistant matches keyword phrases and words, not meaning, so a question worded in an unexpected way can get "no source found" even when a section covers it; it says so rather than guessing. All 42 evaluation questions pass, but two of them (H07, T12) led to fixes, so the report also gives the first-run scores (section 7.10).

See `docs/AI_Use_and_Decision_Log.md` for how AI tools were used in building this project.
