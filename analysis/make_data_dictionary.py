"""Write docs/Data_Dictionary.md from the built DuckDB warehouse.

Column names, types and row counts come from the warehouse itself; meanings come from the
comments in sql/schema.sql plus the descriptions below, so the dictionary cannot drift from the
schema. Run after etl/load.py (run_pipeline.py does this automatically).
"""
from __future__ import annotations

import pathlib
import re

import duckdb

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "housing_navigator.duckdb"
SCHEMA = ROOT / "sql" / "schema.sql"
OUT = ROOT / "docs" / "Data_Dictionary.md"

GROUPS = [
    ("Dimensions", ["dim_municipality", "dim_county", "dim_year", "dim_filing_cause", "dim_case_outcome", "dim_policy_topic"]),
    ("Fact tables - filings subject area (2021-2025)", ["fact_eviction_filings", "fact_county_filings",
                                                         "fact_statewide_filings_by_cause", "fact_unallocated_filings"]),
    ("Fact tables - outcomes subject area (2018-2024)", ["fact_town_filings_history", "fact_case_outcomes",
                                                          "fact_case_representation", "fact_judgments_by_cause",
                                                          "fact_outcome_year_summary"]),
    ("Fact tables - affordability (ACS 2020-2024)", ["fact_housing_affordability", "fact_county_affordability"]),
    ("AI assistant knowledge base", ["policy_section"]),
    ("Reference and audit tables", ["ref_mapc_filings_2022h1", "etl_reconciliation", "etl_reconciliation_outcome_reports"]),
    ("Analytical views", ["vw_town_year_rates", "vw_town_profile", "vw_town_long_run"]),
]

TABLE_NOTES = {
    "dim_municipality": "One row per legal Massachusetts city or town (351). Conformed dimension shared by the town-level facts.",
    "dim_county": "One row per county (14).",
    "dim_year": "One row per calendar year of filing (2018-2025). Flags show which source covers the year: yearly filing reports (2021-2025) and/or annual outcome reports (2018-2024).",
    "dim_case_outcome": "How a disposed case ended, using the outcome reports' own grouping of court record entries.",
    "fact_town_filings_history": ("Town filings for 2018-2024 as counted in each year's outcome report, a second read of the same "
                                  "court records about 18 months after filing. 96-99% of cases have a location (75-95% in the "
                                  "filing reports), so this table supports the long-run (pre-pandemic vs recent) comparison. "
                                  "For 2024 it agrees with fact_eviction_filings town by town (r = 0.999)."),
    "fact_case_outcomes": "Statewide counts of disposed cases by why they were filed and how they ended.",
    "fact_case_representation": "Statewide counts of cases by whether each side had a lawyer. Corporate landlords must use one.",
    "fact_judgments_by_cause": "Money judgments that have a dollar amount in the court record, by filing cause (nominal dollars).",
    "fact_outcome_year_summary": "Case totals printed in each outcome report: disposed vs still open, judgments, and who won.",
    "etl_reconciliation_outcome_reports": "One row per outcome report. Proves every case in the report's town table was assigned to a town or kept as unallocated.",
    "vw_town_long_run": ("One row per town: 2018-2019 average, 2020, and 2023-2024 average filings, all from the outcome "
                         "reports so both periods were counted the same way. Used by business question 9."),
    "dim_filing_cause": "The reason a landlord gave for the eviction case, grouped by who is at fault.",
    "dim_policy_topic": "Topics used to group the official source sections the assistant can cite.",
    "policy_section": "One row per verified excerpt of an official law or help source. The assistant may only cite these rows.",
    "ref_mapc_filings_2022h1": ("A published Jan-Jun 2022 eviction-filing dataset for 147 Greater Boston towns (Datawrapper chart "
                                "azEC6, 'Source: Massachusetts Trial Court'; towns interpolated from ZIP codes; community types "
                                "follow MAPC's typology). Used only to cross-check our town totals. The chart names no publisher; "
                                "the table keeps its original 'mapc' name."),
    "etl_reconciliation": "One row per year. Proves every filing on the source page was either assigned to a town or kept as unallocated.",
    "vw_town_year_rates": "One row per town and year: filings and the filing rate per 1,000 renter households.",
    "vw_town_profile": ("One row per town: 2024-2025 average filings joined to the ACS affordability measures. "
                        "Used by business questions 1 and 2, the dashboard and the assistant's town look-up."),
}

COLUMN_NOTES = {
    "etl_reconciliation": {
        "year_key": "Calendar year",
        "total_cases_reported": "Total cases shown on the source page for the year",
        "parsed_place_total": "Sum of the place-level rows we parsed from the page",
        "allocated_to_towns": "Filings assigned to one of the 351 towns",
        "unallocated": "Filings with a missing, invalid, ambiguous or out-of-state location",
        "difference_vs_page_total": "total_cases_reported - parsed_place_total (should be small)",
        "pct_allocated": "allocated_to_towns as a % of total_cases_reported",
    },
    "ref_mapc_filings_2022h1": {
        "municipality_key": "Matching town in dim_municipality (NULL if the published name did not match)",
        "place_name": "Place name as published",
        "community_type": "Community type (MAPC typology)",
        "filings_2022h1": "Eviction filings, January-June 2022",
        "renter_units": "Renter-occupied units (the dataset's denominator, ACS 2016-2020)",
        "filing_rate_per_1000": "The dataset's filings per 1,000 renter units",
    },
    "vw_town_year_rates": {
        "town_name": "Legal city/town name", "county_name": "County", "town_type": "city | town | city (town form)",
        "size_band": "Population band", "year": "Calendar year", "filings": "Filings allocated to the town that year",
        "renter_households": "ACS renter households (denominator)",
        "filings_per_1000_renters": "1,000 x filings / renter households, 1 decimal",
    },
    "etl_reconciliation_outcome_reports": {
        "year_key": "Filing year covered by the outcome report",
        "total_cases_reported": "Total cases shown in the outcome report",
        "parsed_place_total": "Sum of the place-level rows parsed from the report",
        "allocated_to_towns": "Cases assigned to one of the 351 towns",
        "unallocated": "Cases with a missing, invalid, ambiguous or out-of-state location",
        "difference_vs_page_total": "total_cases_reported - parsed_place_total",
        "pct_allocated": "allocated_to_towns as a % of total_cases_reported",
    },
    "vw_town_long_run": {
        "town_name": "Legal city/town name",
        "avg_filings_2018_19": "Average yearly filings, 2018-2019 (pre-pandemic baseline)",
        "filings_2020": "Filings in 2020 (eviction moratorium year)",
        "avg_filings_2023_24": "Average yearly filings, 2023-2024",
        "pct_change_vs_2018_19": "% change of the 2023-24 average vs the 2018-19 average (NULL if no baseline filings)",
    },
    "fact_case_outcomes": {"cases": "Disposed cases with this cause and outcome"},
    "fact_judgments_by_cause": {
        "judgments_with_amount": "Judgments entered with a recorded dollar amount",
        "total_amount_usd": "Sum of those judgments, dollars (nominal)",
        "avg_amount_usd": "Average judgment, dollars (nominal)",
        "max_amount_usd": "Largest judgment, dollars (nominal)",
    },
    "fact_outcome_year_summary": {
        "total_cases": "Cases filed in the year, as counted in the outcome report",
        "no_judgment": "Disposed cases with no judgment",
        "judgments_for_plaintiff": "Judgments won by the landlord side",
        "judgments_for_defendant": "Judgments won by the tenant side",
        "judgments_party_unknown": "Judgments where the record does not show who won",
    },
    "fact_case_representation": {"cases": "Cases (each case counted once for each side)",
                                 "has_attorney": "TRUE if that side had a lawyer of record (limited-assistance lawyers included)",
                                 "party_type": "`corporate entity` (a lawyer is required) or `natural person` (a lawyer is optional)"},
    "vw_town_profile": {
        "town_name": "Legal city/town name",
        "avg_annual_filings_2024_25": "Average yearly filings over 2024 and 2025 (0 if none)",
        "filing_rate_per_1000_renters": "1,000 x avg_annual_filings_2024_25 / renter households, 1 decimal",
    },
    "dim_year": {
        "period_start": "First day of the filing period",
        "period_end": "Last day of the filing period",
    },
    "dim_policy_topic": {
        "topic_name": "Short topic code used in the code and the usage log",
        "topic_label": "Topic name shown to users",
    },
    "policy_section": {
        "section_id": "Citation ID shown in answers, e.g. [MGL-186-14]",
        "title": "Short plain-English title of the rule",
        "publisher": "Official body that publishes the source",
        "url": "Official page the excerpt was copied from",
        "section_locator": "Chapter / section or page heading of the excerpt",
        "conditions": "When the rule applies or does not, `|` separated",
        "keywords": "Extra search words used by the retriever",
        "source_sha256": "SHA-256 of the downloaded source page (proves which version was checked)",
        "retrieved_at": "When the source page was downloaded (UTC)",
        "review_status": "Human review state of the plain-language summary",
    },
}

KEY_DIM = {"municipality_key": "dim_municipality", "county_key": "dim_county",
           "cause_key": "dim_filing_cause", "outcome_key": "dim_case_outcome", "topic_key": "dim_policy_topic"}

# Kimball bus matrix: which conformed dimensions each fact table uses
BUS = {"fact_eviction_filings": "MY", "fact_county_filings": "CY", "fact_statewide_filings_by_cause": "YF",
       "fact_unallocated_filings": "Y", "fact_town_filings_history": "MY", "fact_case_outcomes": "YFO",
       "fact_case_representation": "Y", "fact_judgments_by_cause": "YF", "fact_outcome_year_summary": "Y",
       "fact_housing_affordability": "M", "fact_county_affordability": "C", "policy_section": "T"}
BUS_DIMS = [("M", "dim_municipality"), ("C", "dim_county"), ("Y", "dim_year"), ("F", "dim_filing_cause"),
            ("O", "dim_case_outcome"), ("T", "dim_policy_topic")]
YEAR_COLS = {"year", "year_key"}


def schema_comments() -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """Return {table: {column: comment}} and {table: grain} parsed from sql/schema.sql."""
    cols: dict[str, dict[str, str]] = {}
    grains: dict[str, str] = {}
    table, pending_grain = None, None
    for line in SCHEMA.read_text(encoding="utf-8").splitlines():
        g = re.match(r"\s*--\s*GRAIN:\s*(.+)", line)
        if g:
            pending_grain = g.group(1).strip()
            continue
        t = re.match(r"\s*CREATE (?:TABLE|VIEW)\s+(\w+)", line)
        if t:
            table = t.group(1)
            cols.setdefault(table, {})
            if pending_grain:
                grains[table] = pending_grain
            pending_grain = None
            continue
        if table and line.strip().startswith(");"):
            table = None
            continue
        c = re.match(r"\s*(\w+)\s+[A-Z]+.*?--\s*(.+)$", line)
        if table and c and c.group(1).upper() not in {"PRIMARY", "FOREIGN", "UNIQUE", "CHECK"}:
            cols[table][c.group(1)] = c.group(2).strip()
    return cols, grains


def describe(col: str, comments: dict[str, str], table: str, all_comments: dict[str, dict[str, str]]) -> str:
    if col in COLUMN_NOTES.get(table, {}):
        return COLUMN_NOTES[table][col]
    if col in comments:
        return comments[col]
    if col in KEY_DIM:
        return "Surrogate key (primary key)" if KEY_DIM[col] == table else f"Foreign key to {KEY_DIM[col]}"
    if col == "year_key":
        return "Calendar year (key to dim_year)"
    for other in ("fact_housing_affordability", "dim_municipality", "fact_eviction_filings"):
        if col in all_comments.get(other, {}):
            return all_comments[other][col]
    generic = {
        "county_name": "County",
        "population": "Total population (ACS)", "occupied_households": "Occupied housing units (ACS)",
        "renter_households": "Renter-occupied households (ACS)", "renter_share_pct": "Renter households as % of occupied households",
        "median_gross_rent": "Median gross rent, dollars / month (ACS)",
        "median_renter_income": "Median household income of renters, dollars / year (ACS)",
        "filings": "Eviction (summary process) cases filed",
    }
    return generic.get(col, "")


def values_hint(con: duckdb.DuckDBPyConnection, table: str, col: str, dtype: str) -> str:
    if col.endswith("_key") or col in {"excerpt", "plain_language_summary", "url", "source_sha256", "keywords",
                                       "conditions", "title", "census_geoid"}:
        return ""
    if dtype.startswith("VARCHAR"):
        vals = con.execute(f'SELECT DISTINCT "{col}" FROM {table} WHERE "{col}" IS NOT NULL ORDER BY 1 LIMIT 7').fetchall()
        n = con.execute(f'SELECT COUNT(DISTINCT "{col}") FROM {table}').fetchone()[0]
        if n <= 6:
            return ", ".join(f"`{v[0]}`" for v in vals)
        return f"{n} distinct, e.g. `{vals[0][0]}`"
    if dtype in {"INTEGER", "BIGINT", "DOUBLE", "DECIMAL", "HUGEINT"} or dtype.startswith("DECIMAL"):
        lo, hi = con.execute(f'SELECT MIN("{col}"), MAX("{col}") FROM {table}').fetchone()
        if lo is None:
            return ""
        if col in YEAR_COLS:
            return f"{lo} to {hi}"
        fmt =(lambda x: f"{x:,.1f}") if isinstance(lo, float) or isinstance(hi, float) else (lambda x: f"{int(x):,}")
        return f"{fmt(lo)} to {fmt(hi)}"
    if dtype == "DATE":
        lo, hi = con.execute(f'SELECT MIN("{col}"), MAX("{col}") FROM {table}').fetchone()
        return f"{lo} to {hi}"
    return ""


def main() -> None:
    comments, grains = schema_comments()
    con = duckdb.connect(str(DB), read_only=True)
    lines = [
        "# Data Dictionary - Housing Policy Navigator warehouse",
        "",
        "IT471 | Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan",
        "",
        "Generated by `analysis/make_data_dictionary.py` from `warehouse/housing_navigator.duckdb` and the comments in "
        "`sql/schema.sql`. Names, types and row counts are read from the built warehouse. The value ranges are those "
        "in the submitted data.",
        "",
        "**Conventions**",
        "",
        "- `*_key` columns are integer surrogate keys. `year_key` is the calendar year itself.",
        "- Every fact table states its **grain** (what one row means) below and in `sql/schema.sql`.",
        "- *Filing rate* = filings per 1,000 renter households (ACS 2020-2024 5-year). Town and county rates use the "
        "2024-2025 average, because 92-95% of filings in those years name a location (75-81% in 2021-2023).",
        "- *Statewide rate* (34.5 per 1,000) counts only filings that name a town; counting every filing gives about 36.8.",
        "- Percentages are stored as 0-100, not 0-1.",
        "- Rent burden (30%+ / 50%+) follows the Census table B25070 groups (30.0% or more, 50.0% or more) and leaves out "
        "renters whose burden cannot be computed (no cash rent, or zero or negative income), as the Census Bureau does.",
        "- Very small towns have few renter households, so their ACS estimates are noisy (some show 0% or 100% rent "
        "burden). The analyses therefore use only towns with at least 500 renter households (1,000 for the "
        "highest-rate ranking in business question 1).",
        "",
        "**Contents**",
        "",
    ]
    for group, tables in GROUPS:
        lines.append(f"- {group}: " + ", ".join(f"[`{t}`](#{t})" for t in tables))
    lines.append("- Separate usage log: [`fact_assistant_question`](#fact_assistant_question)")
    lines += ["", "## Bus matrix (which dimensions each fact table uses)", "",
              "A `dim_municipality` fact can also roll up to county through `dim_municipality.county_key`.", "",
              "| Fact table | Grain | " + " | ".join(f"`{d}`" for _, d in BUS_DIMS) + " |",
              "|---|---|" + "---|" * len(BUS_DIMS)]
    for fact, uses in BUS.items():
        lines.append(f"| `{fact}` | {grains.get(fact, '')} | " + " | ".join("X" if k in uses else "" for k, _ in BUS_DIMS) + " |")

    for group, tables in GROUPS:
        lines += ["", f"## {group}"]
        for t in tables:
            n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            cols = con.execute("SELECT column_name, data_type FROM information_schema.columns "
                               "WHERE table_schema='main' AND table_name=? ORDER BY ordinal_position", [t]).fetchall()
            lines += ["", f"### {t}", ""]
            if t in TABLE_NOTES:
                lines.append(TABLE_NOTES[t])
                lines.append("")
            if t in grains:
                lines.append(f"**Grain:** {grains[t]}  ")
            lines += [f"**Rows:** {n:,}", "", "| Column | Type | Meaning | Values in the data |", "|---|---|---|---|"]
            for col, dtype in cols:
                meaning = describe(col, comments.get(t, {}), t, comments).replace("|", "\\|")
                hint = values_hint(con, t, col, dtype).replace("|", "\\|")
                lines.append(f"| `{col}` | {dtype} | {meaning} | {hint} |")
    con.close()

    lines += [
        "",
        "## Separate usage log",
        "",
        "### fact_assistant_question",
        "",
        "Stored in `warehouse/assistant_log.duckdb` (created on first use, not part of the submission) so the "
        "dashboard can open the main warehouse read-only. **No question text, names or other personal data are stored.**",
        "",
        "**Grain:** one question asked in the app",
        "",
        "| Column | Type | Meaning |",
        "|---|---|---|",
        "| `asked_at` | TIMESTAMP | When the question was asked |",
        "| `topic_name` | VARCHAR | Policy topic of the top source found (NULL if none) |",
        "| `outcome` | VARCHAR | `answered`, `no_source_found` or `refused_out_of_scope` |",
        "| `sources_cited` | INTEGER | Number of official sources shown with the answer |",
        "| `answer_mode` | VARCHAR | `llm` (Claude via LangChain) or `retrieval_only` (verified sources only) |",
        "| `towns_looked_up` | INTEGER | Number of towns whose statistics were added to the answer |",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
