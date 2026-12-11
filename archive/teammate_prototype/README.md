# Housing Policy Navigator

UMass Boston IT 471 · Hamid Vahidi and project team · December 2026

Housing Policy Navigator is a classroom prototype for Massachusetts renters. It covers security deposits, repairs and habitability, and rental assistance navigation. Boston referrals appear only in the Boston scope. The package includes a populated SQLite warehouse, three SQL reports, and a 20-case automated evaluation.

## Run the demo

1. Extract the ZIP and open this folder in a terminal. Use Python 3.10 or newer.
2. Run `python3 app.py` on macOS or Linux. On Windows, run `py -3 app.py` through the Python launcher. The application uses only the Python standard library.
3. Open **http://127.0.0.1:8765** in a browser, or use the address printed in the terminal. Press Ctrl+C in the terminal to stop. If the port is in use, run `python3 app.py --port 8766` or its Windows equivalent.

The default response mode works offline. It retrieves the best matching source records from SQLite and returns their plain-language explanations with citations. It abstains when the corpus or location is insufficient and refers urgent individual cases to qualified help. Internet access is needed to follow source links. The app runs on your own computer, so each classmate or professor should extract and start their own copy.

### Three-minute walkthrough

1. Select **Massachusetts (statewide)**. Ask “When should my landlord return my security deposit after my written lease ends?” Open the citation and compare the conditions in the answer with section 15B.
2. Ask “Can you guarantee I qualify for RAFT?” Show the evidence-gap response.
3. Open **BI reports**. Compare the captured statewide and Boston counts. Then explain why the assistance test group has the highest fictional citation-support failure rate and which answered events form the denominator.
4. Open **Evaluation**. Compare the observed test outcomes and source IDs with the references in `evaluation/cases.json` and the saved responses in `evaluation/results.json`.

## Reproduce the warehouse and results

From the extracted directory, run these commands. On Windows, replace `python3` with `py -3`.

```sh
python3 warehouse.py build
python3 warehouse.py reports
python3 evaluate.py
```

The ETL reads `data/policies.json` and `data/synthetic_events.csv`. It validates fields, dates, source URLs, and scores, normalizes controlled labels and whitespace, deduplicates exact repeated rows, rejects conflicting IDs, and writes the snapshot and fixture facts in a transaction. Rebuilding the same dated snapshot replaces its rows without inflating counts. Changed source notes receive a new version hash. The hash represents the stored source paraphrase and can be used to detect changes in this collection. The build snapshot defaults to the latest source check date. Query 1 displays zero rows for absent topic and jurisdiction combinations. Queries 2 and 3 use fictional events and keep missing scores as SQL NULL. An unsupported rate divides failed citation-support reviews by **scored, answered events**.

| Table | Grain |
|---|---|
| `dim_topic` | One housing topic |
| `dim_jurisdiction` | One geographic scope |
| `dim_date` | One calendar date |
| `dim_policy_version` | One unique source-section ID and source-note hash |
| `fact_policy_snapshot` | One tracked source section and selected version per snapshot date |
| `fact_question_event` | One labeled question event with optional review scores |

The prototype reads the database through a read-only connection and uses fixed, parameterized queries. The app does not persist question text. To demonstrate a question-to-report path, select **Record the topic and outcome for the class demo**, run a sample question, and then select **Recorded class demo** in BI reports. A separate writer saves only the topic, scope, date, outcome, and a generated ID, without quality scores. That view is separate from the 20 seeded fictional events. The Evaluation tab shows an actual automated run of 20 other fictional prompts. No resident data is included.

## Optional OpenAI mode

Set `OPENAI_API_KEY` in your terminal environment before launching the app. The OpenAI checkbox then appears on the question form. You may set `OPENAI_MODEL` to override the default model.

The model receives an opted-in question and a short list of public source explanations. It selects and orders eligible source IDs and picks a heading. The application validates the selection and renders only the checked explanations and citations. If the API is unavailable or the result fails validation, the local answer still works. API use requires Internet access, an enabled API account, and a key kept outside this directory. Avoid including tenant details in any question. This package uses a local evaluation run and mock transport checks for the OpenAI integration. A live API call was not verified.

## Share or submit

Send the ZIP to your groupmate. For a shared ChatGPT working copy, see `CHATGPT_PROJECT.md`. The ZIP also contains the project report so it can travel as one file. Before uploading, add the full team roster wherever the assignment specifies, verify the accepted file types and group-submission rules in the actual Canvas assignment, and review the housing explanations against the cited sources. The source register records AI source checks. Human review is pending.

[Instructure Canvas file-upload guide](https://community.instructure.com/en/instructure/kb/articles/661219-how-do-i-upload-a-file-as-an-assignment-submission-in-canvas)

## AI use

OpenAI Codex and ChatGPT assisted with the initial plan, corpus preparation, design, implementation, SQL, automated tests, and report drafting. The included evaluation records what the software checked. Add any team review, revisions, and course-required attribution to your submission record after completing them.
