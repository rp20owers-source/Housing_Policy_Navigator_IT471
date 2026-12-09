# Team contributions

**To be completed by the team.** The IT471 Project Overview does not ask for this table, but instructors often do. Each member should fill in their own row; nothing here has been filled in for you.

| Team member | Main responsibilities | Files or sections they led | Also helped with |
|---|---|---|---|
| Hamid Vahidi | | | |
| Ryan Powers | | | |
| Sabrina Soltani | | | |
| Natalie Chan | | | |

## Parts of the project to assign

Use these to describe responsibilities. Each part maps to files in the project and to a report section.

| Part | Files | Report section |
|---|---|---|
| Problem statement and stakeholders | - | 1 |
| Data sources, extraction and provenance | `etl/extract.py`, `data/raw/` | 2 |
| Data warehouse design (fact constellation, data dictionary) | `sql/schema.sql`, `docs/Data_Dictionary.md` | 3 |
| Data preparation (rules R1-R12, crosswalk, reconciliation) | `etl/transform.py`, `etl/load.py`, `data/reference/place_to_town_crosswalk.csv` | 4 |
| SQL analysis of the eight business questions (and the Q2d model) | `sql/analysis/`, `analysis/run_analysis.py`, `analysis/affordability_model.py` | 6-7 |
| BI dashboard | `app/streamlit_app.py` | 5, 7 |
| AI assistant and its evaluation | `app/assistant.py`, `analysis/evaluate_assistant.py`, `data/reference/policy_sections.csv` | 5.2-5.3, 7.10 |
| Review of the plain-language law summaries | `data/reference/policy_sections.csv` | 7.10, `docs/AI_Use_and_Decision_Log.md` |
| Testing | `tests/` | 7.9 |
| Report, slides and demo | `docs/` | all |
