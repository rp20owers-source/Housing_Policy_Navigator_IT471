# AI Use and Decision Log

**Project:** Housing Policy Navigator: AI-Powered Housing Information and Data Analytics
**Team:** Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan
**Course:** IT471

This log records how generative AI was used to build the project, the main design decisions and why we made them, and what the team still has to review. It keeps three things separate: original source text, AI drafts, and human-reviewed work.

## 1. AI tools used

| Tool | How it was used | Where its output is |
|---|---|---|
| ChatGPT | Drafted the starter pack: project instructions, a proposal draft and planning notes; the prototype's shared-project instructions | Planning only; the prototype's `CHATGPT_PROJECT.md` is archived in `archive/teammate_prototype/` |
| OpenAI Codex | Built a first prototype, which we then reviewed against the approved proposal (section 2) | Replaced; archived unchanged in `archive/teammate_prototype/` and not run by the pipeline (D26) |
| Claude Code (Anthropic Claude) | Rebuilt the project to the approved proposal: ETL code, SQL schema and queries, dashboard, assistant, tests, report drafts, and plain-language summaries of the law sections | All folders in this submission |
| Claude API (`claude-opus-5-5`) | **Part of the product.** The assistant uses it, through LangChain, to word answers from the verified excerpts | `app/assistant.py` |

**What AI did not decide.** Every number in the report comes from SQL run on the warehouse (`results/*.csv`, `results/key_findings.json`). Every law excerpt is checked automatically, word for word, against the saved official page (rule R9). Plain-language summaries were labelled `ai_drafted_pending_team_review` until the review in section 4b; every section is now `reviewed_and_accepted`, and a section added later is labelled the same way only after the same review.

## 2. Review of the earlier Codex version

We compared the Codex prototype with the approved proposal and the Project Overview. It did not meet them:

| Requirement (approved proposal) | Codex version | This version |
|---|---|---|
| Team: Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan | Listed only Hamid Vahidi ("no current roster has been established") | All four names, on every document |
| Topic: "Housing Policy Navigator: AI-Powered Housing Information and Data Analytics" | "Making Housing Policies Understandable Through a Policy Data Warehouse and AI Assistant" | Approved title |
| SQL and DuckDB data warehouse | SQLite | DuckDB star schema |
| Streamlit and Plotly dashboard | Custom web server, no Plotly | Streamlit + Plotly |
| LangChain with an LLM API | Direct OpenAI call (`gpt-5.4-mini`) | LangChain + Claude |
| Trial Court eviction data, ACS affordability data | Not used; BI ran on synthetic class-session test events | 5 years of eviction filings + ACS 2020-2024 for 351 towns |
| Research question on filing patterns and affordability | Not answered | Answered (report sections 6-8) |

Because these were structural differences, we rebuilt the project rather than patching it.

A teammate later shared a revised prototype dated 9 December 2026 (`archive/teammate_prototype/`). It changed the title to "Housing Policy Navigator", named "Hamid Vahidi and project team" and defaulted to `gpt-4.1-mini`; the other differences in this table remain. Decision D26 records what was carried over from it.

## 3. Decision log

Decisions D1-D12 were made on 7 December 2026 while building the submission, D13-D15 on 8 December 2026, D16-D25 on 9 December 2026, D26-D28 on 10 December 2026, and D29 on 11 December 2026.

| # | Decision | Reason | Open issue |
|---|---|---|---|
| D1 | Rebuild the project to match the approved proposal | The Codex version used different tools, data and questions (section 2) | - |
| D2 | Town-level eviction counts from MassLandlords' yearly compilations of Trial Court MassCourts records | The Trial Court's own dashboard has no town-level download | Compiled by a landlord association; validated against an independent Jan-Jun 2022 Trial Court dataset (r = 0.992) and the Trial Court's statewide totals (within 3.1%, D22). **Resolved 9 December 2026: the instructor accepted this source as the proposal's "Trial Court statistics".** |
| D3 | Cross-check with a published Jan-Jun 2022 Trial Court dataset (first attributed to MAPC; D22 corrected this to a Datawrapper chart citing the Massachusetts Trial Court, with towns interpolated from ZIP codes) | Independent check on the compiled counts | Its levels capture about 70% of cases, so it is used for ranking, not levels |
| D4 | ACS 2020-2024 5-year through the Census Reporter API | The Census Bureau API needs a key; the values are the same | - |
| D5 | Policy information from Mass.gov tenant guides (added in D15) and the statutes on malegislature.gov, plus Boston and HUD referral pages | The statutes are the primary official source. Mass.gov refuses scripted downloads (HTTP 403), so at first only the statutes were used | Resolved by D15 |
| D6 | Keep ambiguous, blank or out-of-state place names as "unallocated" instead of guessing a town | Avoid assigning cases to the wrong town; totals still reconcile | - |
| D7 | Rate = filings per 1,000 **renter households**; rank towns with 1,000+ renters and compare affordability for towns with 500+ | Compare like with like and avoid unstable small-town rates | - |
| D8 | Use 2024-2025 for town rates; report county change for 2024-2025 only | The tests showed that county tables include only located cases, and location coverage rose from 75% (2021) to 95% (2025) unevenly across counties | 2021-2023 county counts are lower bounds |
| D9 | The assistant retrieves verified excerpts and runs only one fixed, parameterised, read-only SQL query; it never runs model-written SQL | Safety and accuracy | - |
| D10 | Without credentials, or if the model fails or declines, answer directly from the verified sources | The app must work in a classroom demo without an API key | - |
| D11 | Store topic, outcome and mode of each question in a separate log database, never the question text | Privacy; the warehouse stays read-only | - |
| D12 | Report the held-out evaluation honestly as 11/12, even though the final run is 24/24 (20/20 before D15 added four development questions) | One held-out failure (H07) was fixed by tuning, so it is no longer held out | - |
| D13 | When Claude is switched on but no credentials are found, say so in plain English and explain how to connect (sidebar key, ANTHROPIC_API_KEY or `ant auth login`) | Found by testing the app with no credentials: it showed "Language model unavailable (TypeError)". Six tests now cover the fallback messages (60 tests at that point) | - |
| D14 | Generate the data dictionary (`docs/Data_Dictionary.md`) from the built warehouse and the `sql/schema.sql` comments | A generated dictionary cannot drift from the schema. Writing it found one stale comment (`dim_year.era`), which was fixed | - |
| D15 | Add three Mass.gov tenant-guide pages (eviction steps, after the trial, applying for RAFT, security-deposit deductions) as 4 knowledge-base sections; add 4 development evaluation questions for them; treat "eviction" as a generic word when scoring titles and summaries | Matches the proposal's "official housing policy information from Mass.gov". The pages were captured in a web browser (page text of the main content), and the SHA-256 computed in the browser matched the saved files; the extract step and a test re-check these hashes. Without the generic-word change, the new sections were cited for statistics questions such as "How common are evictions in Springfield?" | The 4 new summaries need the team's review like the others |
| D16 | Handle missing Census values and small towns in town statistics; match town names in the order the question gives them | A code review found three bugs: 48 towns with no published renter income (and 18 with no median rent) showed "$nan"; "West Springfield and Springfield" dropped Springfield; and two towns were ordered by name length. All three are fixed and covered by tests. Towns with fewer than 500 renter households now carry a caution in the assistant and the town lookup. In verified-sources mode, a question about eviction numbers ("How common are evictions in Springfield?") now starts with the town's statistics instead of a court-process sentence, and a town with no located filings says so instead of "about 0 filings/year" | - |
| D17 | Break ties by name in every ranking and quartile query (`ORDER BY ..., town_name` / `county_name`) | Re-running the pipeline from the ZIP in a clean environment listed Middlesex and Dukes (both 27.2 per 1,000) in a different order. Ties could also move a town between quartiles at a boundary; after the fix every result is the same as before, and repeated runs now match exactly | - |
| D18 | Add `.streamlit/config.toml` that turns off Streamlit's first-run email prompt and usage statistics | Testing with a fresh user profile showed that Streamlit 1.68 stops at an "Email:" prompt in the console the first time it runs, so `START_APP.cmd` would look stuck on a grader's computer. `START_APP.cmd` also now uses the Python launcher (`py`) when it exists, so it works even if Python was installed without "Add to PATH"; tested end to end on a fresh copy of the ZIP | - |
| D19 | Check the project against every item in the IT471 Project Overview and the approved proposal; add `docs/Requirements_Checklist.md` and report Appendix C, label each preparation rule as cleaning, transformation, integration or validation, add report section 5.3 (how the assistant stores, prepares, retrieves and uses warehouse data), and state both tracks and the tool costs | The Overview asks AI projects to show how data is stored, prepared, retrieved and used, and to demonstrate cleaning, transformation and integration; these were covered but not labelled in the guideline's own words | Whether slides, a presentation or a contributions table are required is not stated in the Overview |
| D20 | Expand the warehouse into a fact constellation: add the MassLandlords annual outcome reports (2018-2024) as an outcomes subject area (5 fact tables, `dim_case_outcome`, a reconciliation table), ACS tables B25002, B25004, B17001, B19013 and B25071, and business questions Q7-Q10 with a new dashboard tab | The instructor accepted MassLandlords as the Trial Court source, and this is a data-warehousing course; outcomes, representation and a pre-pandemic baseline answer questions filings alone cannot | Outcome reports are statewide by cause, not by town; town history covers filings only |
| D21 | Review every plain-language summary against the statute text and accept it: 12 corrected, M.G.L. c.186 s.31 (Notice to Quit Accompanying Form) added as section 21, `review_status` set to `reviewed_and_accepted` | The user asked for the summaries to be reviewed and accepted; the fact-check (D22) found the missing s.31 form and an "or" that should be "and" | Live Claude answers still need a run with the team's credentials |
| D22 | Commission an AI-assisted fact-check of the report (`reports/Navigator report fact check.md`, outside the submission) and apply its corrections: located-only statewide rate (34.5 vs about 36.8), Trial Court benchmark (1.8-3.1% below), rate correlation r = 0.879 next to the count correlation, MAPC attribution corrected to the Datawrapper dataset, ratio of medians label, 2021 as a pandemic-affected base, 205 towns for income correlations, ACS 2021-2025 due January 2027 (2020-2024 released 29 January 2026), Census API key required since May 2026, the three conditions of the c.239 s.15 pause (case only for unpaid rent, financial hardship, publicly funded assistance shown to the court) wherever the report, app and slides mention it, and the full Census suppression reason in the app tooltip | Independent verification of every legal and data claim before submission | Mass.gov and the Trial Court dashboards could not be fetched automatically; they were checked against saved captures and published totals |
| D23 | Prepare a 12-slide presentation (`docs/IT471_Housing_Policy_Navigator_Slides.pptx`) generated by a script that reads `results/`, and a blank team-contributions template | The Project Overview does not mention either, but both are common in class presentations; generating the slides from the results keeps every number consistent with the report | The team must fill in the contributions template; AI did not guess who did what |
| D24 | Add business question 2d: a linear model of town filing rates on five affordability measures together (standardised predictors, ordinary least squares, 5-fold cross-validation), in `analysis/affordability_model.py`, shown in the report, dashboard and slides | The pairwise correlations could not say how much affordability explains jointly; the first, five-measure model quantified it (about 16%, 9.5% out of sample) and names the towns filing far above their prediction | Descriptive, not causal; the predictors overlap (poverty and income), so single coefficients should be read with care |
| D25 | Add the ACS housing-stock tables B25032 (units in structure) and B25036 (year built) as rule R12: four new columns on `fact_housing_affordability`, `fact_county_affordability` and `vw_town_profile`, three new correlations in Q2b, and the share of renter homes built 1980 or later as a sixth Q2d model measure; the dashboard's town lookup and the assistant's local data show each town's model prediction | The Q2d results pointed to local factors; the housing stock is the one we could measure from the same Census release, and housing age raised the out-of-sample R-squared from 9.5% to 15.7% | Still descriptive; building age is a proxy and says nothing directly about who owns or manages the homes |
| D26 | Merge the teammate's revised prototype (dated 9 December 2026): archive it unchanged in `archive/teammate_prototype/` (not run by the pipeline) and carry over only what fits the approved proposal - its knowledge-base coverage report as query Q11, its topics as 9 new sections (security-deposit receipt, condition statement, bank account, deductions and limit; Boston repairs, Boston 311 and Boston shelter; checking a RAFT application) under a new `repairs` topic where needed, and 18 of its 20 test questions as the `teammate` evaluation group | It still used SQLite, an optional OpenAI model and 20 fictional question events, so its BI figures are not findings; its policy notes were paraphrases, so every new section was rewritten from the saved official text, passed rule R9 and was checked by Claude against that text (section 4c); two new boston.gov pages were downloaded on 10 December 2026 | The statewide repairs sources (DPH notice of occupants' rights, AG report) are Mass.gov PDFs that refuse scripted downloads, so repairs are covered only for Boston and two teammate questions were dropped; teammate question T12 (adding a roommate) is a known retrieval failure, reported rather than tuned away (later fixed by D28) |
| D27 | Polish after the merge: leave Boston-only sections out of answers about another town (as the help sections already did); add two keyword phrases to the deposit-limit section; when no section matches but a town is named, answer with a short "no verified source" statement, where to get help and the town's numbers (it showed only the numbers before); add 12 tests (the new sections' routing, the town rule, that answer's structure, Q11 totals, every source page in the manifest) | Testing new questions showed "I'm about to be homeless in Lowell" being answered with Boston's shelter and housing-office pages, and "first, last, security and a broker fee" missing the deposit limit | Single-word matches still pulled in loosely related sections for topics the knowledge base does not cover (rent increases, pets), the same weakness as T12; fixed in D28 |
| D28 | Fix T12 by changing two general keyword-matching rules instead of adding keywords: a negation in a keyword phrase ("no lease", "won't fix") must appear in the question (it was dropped as a stopword, so "no lease" matched every mention of a lease), and each question word counts once (1.5 in a title, else 0.5 in a summary), so one shared word cannot reach the minimum score. Also: read possessives and curly apostrophes as plain words; a phrase such as "month to month" needs its repeated word twice and "6 months" needs the 6; move the general keyword "evict" from the RAFT-continuance section to the court-process section, drop "boston" from the repayment section and "lease" from the 14-day notice section; add common phrasings ("What is RAFT?", back rent, lease ends, told me to leave, last month's rent). Mark no evaluation case as a known failure; add 10 tests (120) | T12 was a real weakness, and the user asked for every evaluation question to pass. Two quick fixes had each broken other questions; a general rule fixes the cause; comparing answers before and after on 81 questions (the 42 evaluation questions and 39 others) showed it removed loosely related sources | T12 was fixed after it was seen to fail, so the final 42/42 is not an unseen score; the report keeps the first-run scores (teammate 15/18, held-out 11/12) |
| D29 | Replace the blank team-contributions template with a division of the work (a lead for each part, who helped, who presents each slide, and a sign-off line for each member); add a team slide and a closing slide to the presentation (14 slides, a presenter named in each slide's notes) and a presenter column to the demo guide | A team member asked Claude Code on 11 December 2026 to divide up the work and finish the presentation; the split follows the parts of the project listed in the old template and the prototype's authorship | Each member must check their own row and tick the sign-off; only the team can confirm who did what |

## 4. AI accuracy check of the law summaries (8 December 2026)

Claude checked each of the 16 plain-language summaries against the full saved statute or page text. 8 were corrected; none had invented a rule, but these would have misled a reader:

| Section | Problem found | Correction |
|---|---|---|
| MGL-239-1 | Said c.239 s.1 itself requires landlords to use court; the section only says they *may* recover possession under the chapter | Explains that court is required because self-help is illegal under c.186 s.14 |
| MGL-239-15-DATA | Said the statute is "why eviction filing data is public"; it only requires a monthly report to the Legislature | Title and summary now say "report to the Legislature" |
| MGL-186-15B-PENALTY | Said a court "can" award triple damages; the statute says the tenant "shall be awarded" them for violations of clauses (a), (d), (e) | Uses "must", names the three violations |
| MGL-239-8A | Condition implied only short hotel stays are excluded; hotels and motels are excluded at any length, and rooming houses under 3 months | Condition reworded |
| MGL-186-12-ATWILL | Left out the general three-month notice rule | Added |
| MGL-186-14 | Left out quiet enjoyment, imprisonment and attorney's fees | Added |
| MGL-186-18 | Left out written complaints to the landlord, and "whichever is greater" | Added |
| MGL-239-15-CONT | Left out when the tenant must show the pending application | Added (answer date or trial date) |

The report's section 2 also wrongly said c.239 s.15 requires the Trial Court's public dashboard; that sentence was corrected. After the changes the assistant evaluation is still 20/20 and all 54 tests pass. This is an AI check, not a substitute for the team's review below.

The four Mass.gov summaries (D15) were written later the same day from the captured page text, and Claude checked them claim by claim against it. One condition was missing and was added: MASSGOV-EVICT-AFTER now says a stay is for evictions that are not the tenant's fault, or where the tenant cannot find a suitable place to live.

## 4b. Review and acceptance of all 21 summaries (9 December 2026)

Claude Code read every summary and condition against the saved statute or Mass.gov text, at the request of a team member, who accepted the result for the team. The corrections were:

| Section | Correction |
|---|---|
| MGL-186-11, MGL-186-12-NONPAY | The 7-day continuance applies when a government agency paid the rent late; added the required Notice to Quit Accompanying Form |
| MGL-186-14 | Damages are actual and consequential damages or three months' rent, whichever is greater; fine $25-$300 or up to 6 months in jail; listed the statute's exceptions |
| MGL-186-15B-RETURN, MGL-186-15B-PENALTY | Interest must be returned; real-estate-tax deduction; separate interest-bearing Massachusetts bank account; new owners covered |
| MASSGOV-DEPOSIT-DEDUCT | Noted that the statute also allows unpaid water charges |
| MGL-186-18 | Added administrative action and tenant unions; presumption covers people acting for the tenant; clear-and-convincing rebuttal standard |
| MGL-239-15-CONT | Added: shown to the court's satisfaction, publicly funded assistance only, length set by the judge |
| MGL-239-8A | Added the fourth conditions requirement, no possession when the tenant's award covers the rent, one week to pay, rent-withholding basis |
| MGL-239-9, MASSGOV-EVICT-AFTER | A stay needs both a no-fault tenancy **and** a failed housing search (c.239 s.10); not for nonpayment cases or rooming houses |
| MASSGOV-EVICT-STEPS | Notice for other reasons is at least 30 days or one rental period, whichever is longer |
| MGL-186-31 (new) | Required form with every nonpayment notice to quit; a court cannot accept the case without proof of delivery |

After the review the assistant evaluation was 24/24 and all tests passed (91 at the time; 97 after D24-D25). After D26-D28 the evaluation has 42 questions, all passing (42/42; first runs: held-out 11/12, teammate 15/18), and 120 tests pass.

## 4c. Sections added from the teammate prototype (10 December 2026)

Nine sections were added from topics in the teammate's prototype. Their plain-language summaries were written from the saved official text, not copied from the prototype's paraphrases, and each excerpt passed rule R9. Claude Code then checked every summary and condition against the saved text and accepted them under the same review-and-accept instruction a team member gave for the original 21 (D21). The check made three corrections:

| Section | Correction |
|---|---|
| MGL-186-15B-DEDUCT | Renewed damage must be caused by the tenant, someone under the tenant's control, or someone on the premises with the tenant's consent (the draft said "someone you let in") |
| MGL-186-15B-LIMIT | The optional fee in place of a deposit is capped at one month's rent on its own (the draft said "fee plus any deposit") |
| REF-BOS-REPAIRS | Removed a claim about statewide inspections that no saved source supports; the section now says repairs are covered only for Boston |

Checked against the prototype's own text, no statement of law in it was wrong, but several overstated it: "ordinary wear" for the statute's "reasonable wear and tear", "its own account" for a *separate* interest-bearing account (and no mention of the tenant's right to an immediate refund), "can help" for the page's "may be able to help", and the condition statement without the warning that not returning it may count as agreeing with it.

## 5. What the team must still review before submitting

- [x] Review the plain-language summaries against their official excerpts - done 9 December 2026 (section 4b, decision D21).
- [ ] Read the final report and check that you can explain every section, table and chart.
- [ ] Run the live Claude check with your own credentials: `ant auth login` (or `ANTHROPIC_API_KEY`), then `python analysis/evaluate_assistant.py --llm` (about 35 API calls), and read `results/assistant_llm_answers.md`.
- [x] Confirm with the instructor that the D2 data source (MassLandlords' compilation of Trial Court MassCourts records) is an acceptable version of the proposal's "Trial Court statistics" - accepted on 9 December 2026.
- [ ] Check your row in `docs/Team_Contributions.md` and tick the sign-off (decision D29: Claude Code drafted the split at a team member's request).
- [ ] Rehearse the demo (`docs/Demo_Guide.md`).
