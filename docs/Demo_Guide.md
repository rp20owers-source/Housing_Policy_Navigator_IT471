# Demo Guide (about 8 minutes)

**Housing Policy Navigator: AI-Powered Housing Information and Data Analytics**
Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan

**Before the demo:** run `START_APP.cmd` (or `streamlit run app/streamlit_app.py`) and open http://localhost:8501. The app works offline. For Claude-written answers, sign in with `ant auth login` or set `ANTHROPIC_API_KEY` beforehand and switch on **Use Claude for answers** in the sidebar.

| Time | Presenter | Section | What to show and say |
|---|---|---|---|
| 0:00 | Hamid Vahidi | Problem | **Overview** tab. About 38,000 eviction cases are filed a year in Massachusetts. Tenants struggle to understand the law, and agencies need to know where to send help. Read the research question aloud. |
| 1:00 | Ryan Powers | Architecture | **Data quality & sources** tab, pipeline diagram: extract, then transform (crosswalk, reconciliation), then the DuckDB fact constellation (filings, court outcomes, affordability), then SQL, the dashboard and the assistant. Mention the 351 towns, eight years (2018-2025) and 30 verified sections from Mass.gov, the General Laws, Boston and HUD. |
| 2:00 | Sabrina Soltani | Q1 | **Community explorer.** Randolph, Springfield and Wareham have the highest rates. Use **Look up a town** (e.g. Boston vs. Springfield) and point out that rate is different from volume; under the metrics, the town's rental housing and its Q2d model prediction (Randolph files about 66 per 1,000 above what its affordability predicts). Show the concentration box (47% of located filings vs. 39% of renters). |
| 3:00 | Sabrina Soltani | Q2 | **Affordability & evictions.** Show the scatter and the quartile bars: the lowest-income towns have about twice the filing rate. Switch the measure to *Median renter income*. Scroll to **All measures together**: five affordability measures plus the age of the rental housing explain only about 22% of the difference between towns, and Randolph files far above its prediction. Note that correlation is not causation. |
| 4:00 | Sabrina Soltani | Q3 + Q4 | **Trends & causes.** Filings rose from about 22,800 (2021) to about 38,000 and have levelled off. Hampden has the highest county rate. 73% of filings are for non-payment, which is why rental assistance matters. Point out the coverage note. |
| 4:30 | Natalie Chan | Q7-Q9 | **Court outcomes & long run.** Landlords have a lawyer in 89% of cases, tenants in 6%; about one case in five ends in a default. Filings are back at the 2018-19 level, but Norfolk and Middlesex are about 20% above it. |
| 5:00 | Ryan Powers (demo), Hamid Vahidi (sources and evaluation) | AI assistant | **Ask the Navigator.** Ask: "My landlord changed the locks. Is that allowed?", then "I applied for RAFT. Can my landlord still get an eviction judgment?" (the statute), then "How do I apply for RAFT and do I qualify?" (the Mass.gov guide), then "How common are evictions in Springfield?" (warehouse statistics). Open **Sources** to show the official excerpt and link. Ask "Eviction rules in Texas?" to show the scope limit. If time allows, ask "How do I report a heating problem in Boston?" (Boston 311, one of the sections added from the teammate's prototype). |
| 6:30 | Natalie Chan | Quality | Reconciliation tables (filings and outcome reports), independent cross-check (r = 0.992) and Trial Court benchmark (within 3.1%), every excerpt verified verbatim, 120 automated tests, assistant evaluation (42/42; first runs held-out 11/12 and teammate 15/18, before the fixes explained in the report). Show the knowledge-base coverage table (Q11). |
| 7:15 | Sabrina Soltani | Conclusions | Target help by rate and volume; lead with rental assistance; use renter income to prioritise; fund tenant legal help; plan for about 38,000 filings a year; publish better court data. |

**Slides:** `docs/IT471_Housing_Policy_Navigator_Slides.pptx` follows the same order (team, problem, data, architecture, Q1-Q10, assistant, decisions, questions) and has speaker notes naming the presenter of each slide; use it to introduce the project, then switch to the live app. `docs/Team_Contributions.md` lists who leads each part.

**Backup if something fails:** the static charts are in `results/figures/`, app screenshots are in `docs/figures/`, and the report PDF and slides are in `docs/`.
