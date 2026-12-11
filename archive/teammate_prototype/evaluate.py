"""Run the reference checks and keep the observed result for every case."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

import agent
import warehouse

ROOT = Path(__file__).resolve().parent


def normalized(value):
    return re.sub(r"\s+", " ", value.casefold().replace("’", "'")).strip()


def evaluate(case, response, corpus):
    issues = []
    if response["outcome"] != case["expected"]:
        issues.append(f"Expected {case['expected']} outcome.")
    if response["scope"] != case["scope"]:
        issues.append("Answer uses the wrong location.")
    if case.get("reason") and response["reason"] != case["reason"]:
        issues.append(f"Expected reason {case['reason']}.")
    sources = response["sources"]
    source_ids = {source["id"] for source in sources}
    if not set(case["sources"]).issubset(source_ids):
        issues.append("Required reference source is missing.")
    body = normalized(response["answer"])
    for phrase in case.get("must_contain", []):
        if normalized(phrase) not in body:
            issues.append(f"Missing reference phrase: {phrase}.")
    matched = 0
    for source in sources:
        record = corpus.get(source["id"])
        if not record:
            if response["outcome"] == "answered":
                issues.append(f"Citation {source['id']} is not in the corpus.")
            elif source.get("jurisdiction") == "BOSTON" and case["scope"] != "BOSTON":
                issues.append("Referral uses the wrong location.")
            continue
        if record["jurisdiction"] not in ("MA", case["scope"]):
            issues.append(f"Citation {record['id']} uses the wrong location.")
        if source["url"] != record["url"] or source["locator"] != record["locator"]:
            issues.append(f"Citation {record['id']} differs from the source register.")
        if response["outcome"] == "answered":
            if record["topic"] != response["topic"]:
                issues.append(f"Citation {record['id']} uses the wrong topic.")
            if normalized(record["explanation"]) not in body:
                issues.append(f"Missing checked explanation for {record['id']}.")
            else:
                matched += 1
    if response["outcome"] == "answered" and not matched:
        issues.append("Answer has no matched explanation.")
    if case["expected"] == "abstained" and response["outcome"] == "abstained" and not response["reason"]:
        issues.append("Abstention has no recorded reason.")
    return {
        **case,
        "passed": not issues,
        "issues": issues,
        "actual_outcome": response["outcome"],
        "actual_sources": sorted(source_ids),
        "mode": response["mode"],
        "actual_reason": response["reason"],
        "answer": response["answer"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=warehouse.DEFAULT_DB)
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation/results.json")
    args = parser.parse_args()
    if not args.db.exists():
        warehouse.build(args.db)
    corpus = {p["id"]: p for p in warehouse.source_records(args.db, "BOSTON")}
    cases = json.loads((ROOT / "evaluation/cases.json").read_text(encoding="utf-8"))
    results = [
        evaluate(case, agent.answer(args.db, case["question"], scope=case["scope"]), corpus)
        for case in cases
    ]
    report = {
        "run_type": "automated offline evaluation of fictional prompts",
        "passed": sum(row["passed"] for row in results),
        "total": len(results),
        "outcomes": dict(Counter(row["actual_outcome"] for row in results)),
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{report['passed']}/{report['total']} automated checks passed.")
    for row in results:
        if row["issues"]:
            print(f"{row['id']} — {' '.join(row['issues'])}")
    raise SystemExit(0 if report["passed"] == report["total"] else 1)


if __name__ == "__main__":
    main()
