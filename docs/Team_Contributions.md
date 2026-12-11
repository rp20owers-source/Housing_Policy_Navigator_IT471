# Team contributions

**Housing Policy Navigator: AI-Powered Housing Information and Data Analytics**
IT471 final project | Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan

The work was split by layer of the system. Each part has one lead, and other members helped as listed. Everyone read the
final report, checked the findings and rehearsed the demo.

| Team member | Role | Led | Also helped with |
|---|---|---|---|
| Hamid Vahidi | Project lead, policy knowledge base | Proposal and problem statement; the first prototype; the topics and test questions for the AI assistant | Review of the plain-language law summaries; assistant evaluation |
| Ryan Powers | Data engineering and integration | Data extraction, ETL rules, the DuckDB warehouse, the AI assistant code, the GitHub repository | Testing; merging the prototype into the final project |
| Sabrina Soltani | Analytics | SQL for the business questions, the affordability model, the charts and the written findings | Data dictionary; conclusions and business decisions |
| Natalie Chan | Dashboard, quality and presentation | Streamlit dashboard, automated tests, slides and demo guide, report editing | Review of the plain-language law summaries; requirements checklist |

## Work by member

### Hamid Vahidi: project lead, policy knowledge base

- Wrote the project proposal and framed the research question, the problem and the stakeholders (report section 1,
  `docs/IT471_Project_Proposal.docx`).
- Built the team's first working prototype (`archive/teammate_prototype/`), which set the assistant's topics: security
  deposits, repairs and rental assistance (RAFT).
- Chose the policy topics added to the knowledge base from the prototype (security deposits, Boston repairs, Boston
  311, Boston shelter, RAFT status) in `data/reference/policy_sections.csv`.
- Wrote the 18 `teammate` evaluation questions (`data/reference/assistant_eval_questions.csv`) and proposed the
  knowledge-base coverage report (query Q11, `sql/analysis/q11_knowledge_base_coverage.sql`).
- Helped review the plain-language law summaries against the statute text (`docs/AI_Use_and_Decision_Log.md`,
  sections 4b-4c) and the assistant results (report section 7.10).

### Ryan Powers: data engineering and integration

- Found the data sources and wrote the extract step, which saves every raw file with its URL, download time and
  SHA-256 hash (`etl/extract.py`, `data/raw/`, report section 2).
- Designed the fact constellation and loaded the DuckDB warehouse (`sql/schema.sql`, `etl/load.py`, report section 3).
- Wrote the data-preparation rules R1-R12, the place-to-town crosswalk and the reconciliation checks
  (`etl/transform.py`, `data/reference/place_to_town_crosswalk.csv`, report section 4).
- Built the AI assistant: retrieval of verified law sections, the town statistics query, and Claude through LangChain
  with an offline fallback (`app/assistant.py`, report sections 5.2-5.3).
- Set up the one-command pipeline and the GitHub repository (`run_pipeline.py`, `README.md`), and merged the team
  prototype into the final project (`archive/MERGE_NOTES.md`).

### Sabrina Soltani: analytics

- Turned the research question into the business questions and wrote their SQL (`sql/analysis/`,
  `analysis/run_analysis.py`, report section 6).
- Built the affordability model for question Q2d (`analysis/affordability_model.py`).
- Made the static charts (`results/figures/`) and wrote up the findings for Q1-Q10 (report sections 7.1-7.8).
- Drafted the conclusions and business decisions (report section 8) and helped write the data dictionary
  (`docs/Data_Dictionary.md`).

### Natalie Chan: dashboard, quality and presentation

- Built the Streamlit dashboard and its tabs (`app/streamlit_app.py`, `START_APP.cmd`, report sections 5 and 7) and
  took the app screenshots (`docs/figures/`).
- Wrote and ran the automated tests for keys, grains, totals and the assistant (`tests/`, report section 7.9).
- Prepared the slides and the demo guide (`docs/IT471_Housing_Policy_Navigator_Slides.pptx`, `docs/Demo_Guide.md`),
  edited the final report and kept the requirements checklist (`docs/Requirements_Checklist.md`).
- Helped review the plain-language law summaries.

## Who presents what

| Slides | Topic | Presenter |
|---|---|---|
| 1-3 | Title, team, the problem | Hamid Vahidi |
| 4-6 | Data sources, pipeline, warehouse | Ryan Powers |
| 7-9 | Q1 filing rates, Q2 affordability, Q3-Q4 trends and causes | Sabrina Soltani |
| 10-11 | Q7-Q8 court outcomes, Q9-Q10 long run (with the live dashboard) | Natalie Chan |
| 12 | AI assistant (with the live demo) | Hamid Vahidi (slide), Ryan Powers (live demo) |
| 13 | What the findings mean for decisions | Sabrina Soltani |
| 14 | Questions | Everyone; Natalie Chan moderates |

## Sign-off

Each member checks their row and ticks their name before submission.

- [ ] Hamid Vahidi
- [ ] Ryan Powers
- [ ] Sabrina Soltani
- [ ] Natalie Chan
