"""Draw the architecture (data pipeline) diagram and the star-schema diagram into docs/figures/."""
from __future__ import annotations

import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures"

C_SRC, C_ETL, C_DB, C_USE, EDGE = "#e8f0fc", "#fdf0e4", "#e6f4ec", "#f3e8fb", "#3e4c59"


def box(ax, x, y, w, h, title, body, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=color, ec=EDGE, lw=1.2))
    ax.text(x + w / 2, y + h - 0.17, title, ha="center", va="top", fontsize=9.5, fontweight="bold", color="#1f2933")
    ax.text(x + w / 2, y + h - 0.47, body, ha="center", va="top", fontsize=7.6, color="#323f4b", linespacing=1.35)


def arrow(ax, a, b):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=13, lw=1.3, color=EDGE))


def architecture():
    fig, ax = plt.subplots(figsize=(13, 6.2))
    ax.set_xlim(0, 13); ax.set_ylim(0, 6.2); ax.axis("off")
    srcs = [("Eviction filings & outcomes", "MassCourts summary-process records\n(compiled by MassLandlords)\nfilings 2021-25, outcomes 2018-24"),
            ("Cross-check filings", "Trial Court data, Greater Boston\nJan-Jun 2022, 147 towns"),
            ("Housing affordability", "U.S. Census ACS 2020-2024 5-year\nrent, income, burden, poverty,\nvacancy; 351 towns + 14 counties"),
            ("Official policy text", "M.G.L. c.186 & c.239\n(malegislature.gov), Mass.gov\nguides, City of Boston, HUD")]
    for i, (t, b) in enumerate(srcs):
        box(ax, 0.2, 4.75 - i * 1.5, 2.6, 1.3, t, b, C_SRC)
        arrow(ax, (2.85, 5.4 - i * 1.5), (3.45, 3.3))
    box(ax, 3.5, 3.55, 2.3, 1.6, "1. EXTRACT", "etl/extract.py\nraw snapshots in data/raw\nURL, time, SHA-256 manifest", C_ETL)
    box(ax, 3.5, 1.35, 2.3, 1.95, "2. TRANSFORM", "etl/transform.py\nparse tables, clean names,\nvillage-to-town crosswalk,\nACS rent-burden metrics,\nverify law excerpts", C_ETL)
    arrow(ax, (4.65, 3.55), (4.65, 3.32))
    box(ax, 6.3, 1.35, 2.5, 3.8, "3. LOAD: DuckDB", "etl/load.py\nwarehouse/\nhousing_navigator.duckdb\n\nFact constellation\n6 dimensions, 11 facts\npolicy knowledge base\n3 analytical views\n\nvalidation: row counts,\nkeys, reconciliation", C_DB)
    arrow(ax, (5.85, 2.3), (6.28, 2.6))
    uses = [("SQL analysis", "sql/analysis/*.sql (read-only)\n8 business questions\n+ 2 data-quality checks"),
            ("BI dashboard", "Streamlit + Plotly\nexplorer, affordability, trends,\ncourt outcomes, data quality"),
            ("AI assistant", "LangChain retriever + Claude\ncited, plain-language answers\n+ town statistics (fixed SQL)")]
    for i, (t, b) in enumerate(uses):
        box(ax, 9.3, 4.2 - i * 1.5, 2.5, 1.3, t, b, C_USE)
        arrow(ax, (8.85, 3.25), (9.28, 4.85 - i * 1.5))
    ax.text(12.45, 3.2, "Decisions:\nwhere to target\noutreach, legal aid\nand rental\nassistance;\nhelp renters\nunderstand\ntheir rights", ha="center", va="center", fontsize=8, color="#1f2933")
    for i in range(3):
        arrow(ax, (11.83, 4.85 - i * 1.5), (11.95, 3.2 + (1 - i) * 0.4))
    ax.set_title("Housing Policy Navigator - data pipeline and architecture", fontsize=12, fontweight="bold")
    fig.tight_layout(); fig.savefig(OUT / "architecture.png", dpi=170); plt.close(fig)


C_OUT, C_AFF, C_KB = "#fdf0e4", "#e3f2f7", "#f3e8fb"


def star_schema():
    """Fact constellation: two eviction subject areas + affordability share conformed dimensions."""
    fig, ax = plt.subplots(figsize=(15, 9.6))
    ax.set_xlim(0, 16.6); ax.set_ylim(-0.5, 10.6); ax.axis("off")
    W, H = 2.95, 1.05
    dims = {  # name: (x, y, w, h, body)
        "dim_municipality": (0.15, 5.45, 2.55, 1.75, "municipality_key (PK)\ntown_name, town_type\ncounty_key (FK)\ncensus_geoid, size_band\nmapc_community_type"),
        "dim_county": (0.15, 1.35, 2.55, 1.0, "county_key (PK)\ncounty_name"),
        "dim_year": (6.75, 4.05, 2.9, 1.75, "year_key (PK), era\nperiod_start, period_end\nhas_filing_report (2021-25)\nhas_outcome_report (2018-24)"),
        "dim_filing_cause": (13.85, 2.65, 2.6, 1.2, "cause_key (PK)\ncause_name, fault_group"),
        "dim_case_outcome": (13.85, 0.15, 2.6, 1.45, "outcome_key (PK)\noutcome_name\ncourt_record_terms\ntenant_meaning"),
        "dim_policy_topic": (10.75, 9.3, 2.6, 0.95, "topic_key (PK)\ntopic_name, topic_label"),
    }
    facts = {  # name: (x, y, color, body)
        "fact_housing_affordability": (3.3, 7.95, C_AFF, "town x ACS release\nrent, income, burden, poverty,\nvacancy, B25071, housing stock"),
        "fact_eviction_filings": (3.3, 6.6, C_DB, "town x year (2021-25)\nfilings"),
        "fact_town_filings_history": (3.3, 5.25, C_OUT, "town x year (2018-24)\nfilings (later, fuller read)"),
        "fact_county_filings": (3.3, 2.55, C_DB, "county x year (2021-25)\nfilings"),
        "fact_county_affordability": (3.3, 1.2, C_AFF, "county x ACS release\nrent, income, burden, poverty,\nvacancy, housing stock"),
        "fact_unallocated_filings": (10.35, 7.95, C_DB, "year x reason\nfilings with no usable town"),
        "fact_outcome_year_summary": (10.35, 6.6, C_OUT, "year (2018-24)\ndisposed, judgments, winner"),
        "fact_case_representation": (10.35, 5.25, C_OUT, "year x party role x party type\nx has_attorney: cases"),
        "fact_statewide_filings_by_cause": (10.35, 3.9, C_DB, "cause x year (2021-25)\nfilings"),
        "fact_judgments_by_cause": (10.35, 2.55, C_OUT, "cause x year (2018-24)\njudgments, $ total / avg / max"),
        "fact_case_outcomes": (10.35, 1.2, C_OUT, "cause x outcome x year\n(2018-24): cases"),
        "policy_section": (6.75, 9.3, C_KB, "one verified excerpt\nexcerpt, summary, url, sha256"),
    }
    line = dict(color="#7b8794", lw=1.1, zorder=0)
    mid = lambda name: facts[name][1] + H / 2  # noqa: E731
    # dim_year bus: left trunk x=6.45, right trunk x=9.95
    left_year = ["fact_eviction_filings", "fact_town_filings_history", "fact_county_filings"]
    right_year = ["fact_unallocated_filings", "fact_outcome_year_summary", "fact_case_representation",
                  "fact_statewide_filings_by_cause", "fact_judgments_by_cause", "fact_case_outcomes"]
    ax.plot([6.45, 6.45], [min(map(mid, left_year)), max(map(mid, left_year))], **line)
    ax.plot([6.45, 6.75], [4.9, 4.9], **line)
    for f in left_year:
        ax.plot([6.25, 6.45], [mid(f), mid(f)], **line)
    ax.plot([9.95, 9.95], [min(map(mid, right_year)), max(map(mid, right_year))], **line)
    ax.plot([9.65, 9.95], [4.9, 4.9], **line)
    for f in right_year:
        ax.plot([9.95, 10.35], [mid(f), mid(f)], **line)
    # municipality and county buses
    for f in ["fact_housing_affordability", "fact_eviction_filings", "fact_town_filings_history"]:
        ax.plot([2.7, 3.3], [6.3, mid(f)], **line)
    for f in ["fact_county_filings", "fact_county_affordability"]:
        ax.plot([2.7, 3.3], [1.85, mid(f)], **line)
    ax.plot([1.42, 1.42], [5.45, 2.35], color="#7b8794", lw=0.9, ls="--", zorder=0)
    ax.text(1.55, 3.9, "dim_municipality.county_key\n-> dim_county (roll-up)", fontsize=7, style="italic", color="#52606d", va="center")
    # cause and outcome
    for f in ["fact_statewide_filings_by_cause", "fact_judgments_by_cause", "fact_case_outcomes"]:
        ax.plot([13.3, 13.85], [mid(f), 3.25], **line)
    ax.plot([13.3, 13.85], [mid("fact_case_outcomes"), 0.9], **line)
    ax.plot([9.7, 10.75], [9.78, 9.78], **line)
    for name, (x, y, w, h, body) in dims.items():
        box(ax, x, y, w, h, name, body, C_SRC)
    for name, (x, y, color, body) in facts.items():
        box(ax, x, y, W, H if name != "policy_section" else 0.95, name, body, color)
    legend = [(C_SRC, "conformed dimension"), (C_DB, "FILINGS (yearly filing reports, 2021-25)"),
              (C_OUT, "OUTCOMES (annual outcome reports, 2018-24)"), (C_AFF, "AFFORDABILITY (ACS 2020-24)"),
              (C_KB, "assistant knowledge base")]
    x = 0.4
    for c, t in legend:
        ax.add_patch(FancyBboxPatch((x, -0.42), 0.3, 0.22, boxstyle="round,pad=0.01", fc=c, ec=EDGE, lw=0.8))
        ax.text(x + 0.4, -0.31, t, fontsize=7.6, va="center", color="#323f4b")
        x += 0.4 + 0.075 * len(t) + 0.55
    ax.text(8.3, 10.45, "DuckDB warehouse: fact constellation (star schemas sharing conformed dimensions)", ha="center", fontsize=12.5, fontweight="bold")
    ax.text(8.3, 0.02, "Views: vw_town_year_rates | vw_town_profile (2024-25 rate + affordability) | vw_town_long_run (2018-19 vs 2023-24)",
            ha="center", fontsize=8, style="italic")
    fig.tight_layout(); fig.savefig(OUT / "star_schema.png", dpi=170); plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    architecture()
    star_schema()
    print("diagrams written to", OUT)
