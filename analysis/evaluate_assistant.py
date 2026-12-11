"""Evaluate the assistant on the reference questions in data/reference/assistant_eval_questions.csv.

Default (free, no API key): retrieval-only mode. A case passes when (1) the outcome matches
(answered / refused_out_of_scope / no_source_found), (2) the expected official section is among
the cited sources, and (3) the expected town's statistics were looked up. 'development' cases were
used while tuning the retriever; 'held_out' cases were written separately and not used for tuning;
'teammate' cases were adapted from the team's earlier prototype (T12 is a documented known failure).

--llm (paid, needs ANTHROPIC_API_KEY or `ant auth login`): the same questions answered by Claude.
On top of the three checks above, a case passes only when
  (4) the answer really came from Claude (no fallback),
  (5) every [section ID] Claude cites is one of the sources it was given (no invented citations),
      and an answer that had sources cites at least one of them,
  (6) the answer uses the required headings and ends with the not-legal-advice disclaimer, and
  (7) when town statistics were supplied, the town's filing rate appears in the answer unchanged.
The full answers are written to results/assistant_llm_answers.md for human review.

Run:  python analysis/evaluate_assistant.py            (retrieval-only, free)
      python analysis/evaluate_assistant.py --llm      (Claude, about 24 API calls)
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
import time

import duckdb
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from assistant import DEFAULT_MODEL, DISCLAIMER, Navigator, llm_available, make_llm  # noqa: E402

CITATION = re.compile(r"\[([A-Z]{2,}[A-Z0-9-]*\d[A-Z0-9-]*|REF-[A-Z0-9-]+|MASSGOV-[A-Z0-9-]+)\]")


def llm_checks(ans, expected_outcome: str) -> dict:
    """Checks 4-7 for an LLM answer (see module docstring)."""
    if expected_outcome != "answered" or ans.outcome != "answered":
        # out-of-scope and no-source answers are fixed text; Claude is (correctly) never called
        return {"used_llm": ans.mode == "retrieval_only", "citations_grounded": True, "format_ok": DISCLAIMER in ans.text,
                "numbers_ok": True, "uncited_ids": ""}
    given = {s["section_id"] for s in ans.sources}
    cited = set(CITATION.findall(ans.text))
    uncited = sorted(cited - given)
    grounded = not uncited and (bool(cited) or not given)
    format_ok = "**Short answer**" in ans.text and DISCLAIMER.rstrip(".") in ans.text
    numbers_ok = all(f"{s['filing_rate_per_1000_renters']}" in ans.text for s in ans.stats
                     if s.get("filing_rate_per_1000_renters") is not None)
    return {"used_llm": ans.mode == "llm", "citations_grounded": grounded, "format_ok": format_ok,
            "numbers_ok": numbers_ok, "uncited_ids": ";".join(uncited)}


def evaluate(llm=None) -> tuple[pd.DataFrame, list[str]]:
    cases = pd.read_csv(ROOT / "data" / "reference" / "assistant_eval_questions.csv", keep_default_na=False)
    con = duckdb.connect(str(ROOT / "warehouse" / "housing_navigator.duckdb"), read_only=True)
    nav = Navigator(con, llm=llm)
    rows, transcript = [], []
    for c in cases.itertuples():
        start = time.perf_counter()
        ans = nav.ask(c.question)
        seconds = round(time.perf_counter() - start, 1)
        cited = [s["section_id"] for s in ans.sources]
        towns = [s["town_name"] for s in ans.stats]
        ok_outcome = ans.outcome == c.expected_outcome
        ok_section = (not c.expected_section_id) or c.expected_section_id in cited
        ok_town = (not c.expected_town) or c.expected_town in towns
        row = {"case_id": c.case_id, "split": c.split, "question": c.question,
               "expected_outcome": c.expected_outcome, "actual_outcome": ans.outcome,
               "expected_section_id": c.expected_section_id, "cited_sections": ";".join(cited),
               "expected_town": c.expected_town, "towns_looked_up": ";".join(towns)}
        passed = ok_outcome and ok_section and ok_town
        if llm is not None:
            extra = llm_checks(ans, c.expected_outcome)
            usage = ans.usage or {}
            row.update(extra, answer_mode=ans.mode, fallback_note=ans.note or "", seconds=seconds,
                       input_tokens=usage.get("input_tokens", 0), output_tokens=usage.get("output_tokens", 0))
            passed = passed and extra["used_llm"] and extra["citations_grounded"] and extra["format_ok"] and extra["numbers_ok"]
            transcript += [f"## {c.case_id} ({c.split}) - {'PASS' if passed else 'FAIL'}", "", f"**Question:** {c.question}", "",
                           f"*Mode: {ans.mode}; sources given: {', '.join(cited) or 'none'}; towns: {', '.join(towns) or 'none'}*", "",
                           ans.text, "", "---", ""]
        row["passed"] = passed
        rows.append(row)
    con.close()
    return pd.DataFrame(rows), transcript


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--llm", action="store_true", help="answer with Claude (paid API calls)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()
    out = ROOT / "results"
    out.mkdir(exist_ok=True)

    if args.llm:
        if not llm_available():
            sys.exit("No Claude credentials found: set ANTHROPIC_API_KEY or run `ant auth login`, then try again.")
        df, transcript = evaluate(make_llm(args.model))
        df.insert(0, "model", args.model)
        df.to_csv(out / "assistant_evaluation_llm.csv", index=False)
        tin, tout = int(df.input_tokens.sum()), int(df.output_tokens.sum())
        header = [f"# Assistant answers from Claude ({args.model})", "",
                  f"Run {time.strftime('%Y-%m-%d %H:%M')}: {int(df.passed.sum())}/{len(df)} cases passed; "
                  f"{tin:,} input and {tout:,} output tokens. Each answer below is exactly what a user would see.", ""]
        (out / "assistant_llm_answers.md").write_text("\n".join(header + transcript), encoding="utf-8")
        cols = ["case_id", "split", "answer_mode", "citations_grounded", "format_ok", "numbers_ok", "seconds", "passed"]
        print(df[cols].to_string(index=False))
        print(f"tokens: {tin:,} input, {tout:,} output")
    else:
        df, _ = evaluate()
        df.to_csv(out / "assistant_evaluation.csv", index=False)
        print(df[["case_id", "split", "actual_outcome", "cited_sections", "passed"]].to_string(index=False))
    print(df.groupby("split")["passed"].agg(passed="sum", total="count").to_string())
    print(f"overall: {int(df['passed'].sum())}/{len(df)}")


if __name__ == "__main__":
    main()
