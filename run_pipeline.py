"""Housing Policy Navigator - rebuild everything from the saved raw data.

    python run_pipeline.py              # transform -> load -> analysis -> assistant evaluation -> diagrams -> data dictionary
    python run_pipeline.py --download   # first re-download the raw sources (needs internet)
    python run_pipeline.py --test       # also run the automated tests at the end

The raw source snapshots in data/raw are included, so the default run works offline and
reproduces the submitted warehouse, results and figures exactly.
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent
STEPS = [
    ("Transform: clean, standardise and integrate raw sources", "etl/transform.py"),
    ("Load: rebuild the DuckDB star schema and validate it", "etl/load.py"),
    ("Analysis: run the business-question SQL and draw charts", "analysis/run_analysis.py"),
    ("Evaluate the assistant on the reference questions", "analysis/evaluate_assistant.py"),
    ("Draw the architecture and star-schema diagrams", "analysis/make_diagrams.py"),
    ("Write the data dictionary from the warehouse", "analysis/make_data_dictionary.py"),
]


def run(label: str, args: list[str]) -> None:
    print(f"\n=== {label}", flush=True)
    t0 = time.time()
    result = subprocess.run([sys.executable, *args], cwd=ROOT)
    if result.returncode != 0:
        sys.exit(f"FAILED: {label} (exit code {result.returncode})")
    print(f"--- done in {time.time() - t0:.1f}s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--download", action="store_true", help="re-download raw sources before transforming")
    ap.add_argument("--test", action="store_true", help="run pytest after the pipeline")
    opts = ap.parse_args()

    steps = ([("Extract: download raw source snapshots", "etl/extract.py")] if opts.download else []) + STEPS
    for label, script in steps:
        run(label, [script])
    if opts.test:
        run("Automated tests", ["-m", "pytest", "-q", "tests"])
    print("\nPipeline complete. Start the app with:  streamlit run app/streamlit_app.py")


if __name__ == "__main__":
    main()
