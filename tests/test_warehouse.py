"""Data-quality tests for the ETL output and the DuckDB star schema."""
import hashlib
import json

import pandas as pd
import pytest

FACT_FKS = [  # (fact table, fk column, dimension table, dimension key)
    ("fact_eviction_filings", "municipality_key", "dim_municipality", "municipality_key"),
    ("fact_eviction_filings", "year_key", "dim_year", "year_key"),
    ("fact_housing_affordability", "municipality_key", "dim_municipality", "municipality_key"),
    ("fact_county_filings", "county_key", "dim_county", "county_key"),
    ("fact_county_filings", "year_key", "dim_year", "year_key"),
    ("fact_county_affordability", "county_key", "dim_county", "county_key"),
    ("fact_statewide_filings_by_cause", "cause_key", "dim_filing_cause", "cause_key"),
    ("fact_statewide_filings_by_cause", "year_key", "dim_year", "year_key"),
    ("fact_unallocated_filings", "year_key", "dim_year", "year_key"),
    ("fact_town_filings_history", "municipality_key", "dim_municipality", "municipality_key"),
    ("fact_town_filings_history", "year_key", "dim_year", "year_key"),
    ("fact_case_outcomes", "year_key", "dim_year", "year_key"),
    ("fact_case_outcomes", "cause_key", "dim_filing_cause", "cause_key"),
    ("fact_case_outcomes", "outcome_key", "dim_case_outcome", "outcome_key"),
    ("fact_case_representation", "year_key", "dim_year", "year_key"),
    ("fact_judgments_by_cause", "year_key", "dim_year", "year_key"),
    ("fact_judgments_by_cause", "cause_key", "dim_filing_cause", "cause_key"),
    ("fact_outcome_year_summary", "year_key", "dim_year", "year_key"),
    ("dim_municipality", "county_key", "dim_county", "county_key"),
    ("policy_section", "topic_key", "dim_policy_topic", "topic_key"),
]


def test_dimension_sizes(con):
    assert con.execute("SELECT COUNT(*) FROM dim_municipality").fetchone()[0] == 351  # every MA city and town
    assert con.execute("SELECT COUNT(*) FROM dim_county").fetchone()[0] == 14
    years = con.execute("SELECT year_key, has_filing_report, has_outcome_report, era FROM dim_year ORDER BY 1").fetchall()
    assert [y[0] for y in years] == list(range(2018, 2026))
    assert [y[0] for y in years if y[1]] == [2021, 2022, 2023, 2024, 2025]      # yearly filing reports
    assert [y[0] for y in years if y[2]] == list(range(2018, 2025))             # annual outcome reports
    assert years[0][3] == "pre-pandemic baseline" and years[2][3] == "pandemic moratorium year"
    assert con.execute("SELECT COUNT(*) FROM dim_case_outcome").fetchone()[0] == 5


@pytest.mark.parametrize("fact,fk,dim,key", FACT_FKS)
def test_no_orphan_foreign_keys(con, fact, fk, dim, key):
    orphans = con.execute(f"SELECT COUNT(*) FROM {fact} f LEFT JOIN {dim} d ON f.{fk} = d.{key} WHERE d.{key} IS NULL").fetchone()[0]
    assert orphans == 0


def test_fact_grain_is_unique(con):
    dup = con.execute("""SELECT COUNT(*) FROM (SELECT municipality_key, year_key FROM fact_eviction_filings
                         GROUP BY 1, 2 HAVING COUNT(*) > 1)""").fetchone()[0]
    assert dup == 0
    dup = con.execute("""SELECT COUNT(*) FROM (SELECT county_key, year_key FROM fact_county_filings
                         GROUP BY 1, 2 HAVING COUNT(*) > 1)""").fetchone()[0]
    assert dup == 0


def test_every_parsed_filing_is_allocated_or_unallocated(con):
    """R7: town facts + unallocated facts reproduce the parsed source total for every year."""
    rows = con.execute("""
        SELECT r.year_key, r.parsed_place_total,
               (SELECT SUM(filings) FROM fact_eviction_filings f WHERE f.year_key = r.year_key) +
               (SELECT SUM(filings) FROM fact_unallocated_filings u WHERE u.year_key = r.year_key)
        FROM etl_reconciliation r ORDER BY 1""").fetchall()
    assert len(rows) == 5
    for year, parsed, warehouse_total in rows:
        assert parsed == warehouse_total, year


def test_reconciliation_gaps_are_small_and_documented(con):
    df = con.execute("SELECT * FROM etl_reconciliation").df()
    # differences vs the page's own reported total come from the source tables themselves (see report)
    assert (df["difference_vs_page_total"].abs() <= 0.011 * df["total_cases_reported"]).all()
    assert (df["pct_allocated"] >= 70).all()


def test_county_totals_match_allocated_town_totals(con):
    """The source's county table is built from town-level rows, so it matches allocated town filings
    (not the statewide total, which also includes unallocated filings). Caveat for 2021-2025 county trends."""
    rows = con.execute("""
        SELECT c.year_key, c.total, t.total FROM
          (SELECT year_key, SUM(filings) total FROM fact_county_filings GROUP BY 1) c
          JOIN (SELECT year_key, SUM(filings) total FROM fact_eviction_filings GROUP BY 1) t USING (year_key)""").fetchall()
    for year, county_total, town_total in rows:
        assert abs(county_total - town_total) <= 0.02 * town_total, year


def test_cause_totals_match_page_totals(con):
    rows = con.execute("""SELECT r.year_key, r.total_cases_reported, SUM(s.filings) FROM etl_reconciliation r
                          JOIN fact_statewide_filings_by_cause s USING (year_key) GROUP BY 1, 2""").fetchall()
    for year, page_total, cause_total in rows:
        assert page_total == cause_total, year


def test_affordability_values_are_plausible(con):
    df = con.execute("SELECT * FROM fact_housing_affordability").df()
    for col in ("rent_burden_30plus_pct", "rent_burden_50plus_pct", "renter_share_pct", "poverty_rate_pct",
                "rental_vacancy_rate_pct", "median_rent_pct_of_income", "renter_units_single_family_pct",
                "renter_units_2to4_pct", "renter_units_20plus_pct", "renter_units_built_1980_later_pct"):
        if col in df:
            assert df[col].dropna().between(0, 100).all(), col
    assert (df["rent_burden_50plus_pct"].dropna() <= df["rent_burden_30plus_pct"].dropna() + 1e-9).all()


def test_town_profile_view(con):
    df = con.execute("SELECT * FROM vw_town_profile").df()
    assert len(df) == 351
    boston = df[df.town_name == "Boston"].iloc[0]
    assert boston.renter_households > 150_000
    assert 0 < boston.filing_rate_per_1000_renters < 100


def test_mapc_cross_check_correlation(root):
    findings = json.loads((root / "results" / "key_findings.json").read_text(encoding="utf-8"))
    text = json.dumps(findings)
    assert "pearson_r_town_counts" in text
    r = next(v for k, v in _walk(findings) if k == "pearson_r_town_counts")
    assert r >= 0.95


def _walk(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def test_policy_excerpts_are_verbatim_in_saved_official_pages(con, root):
    """R9: every excerpt the assistant can cite appears word-for-word in the saved source page."""
    from transform import flat_text
    sections = pd.read_csv(root / "data" / "reference" / "policy_sections.csv")
    stored = con.execute("SELECT section_id, excerpt, source_sha256 FROM policy_section").df().set_index("section_id")
    assert len(stored) == len(sections) == 30
    for s in sections.itertuples():
        text = flat_text(root / "data" / "raw" / "policy" / s.source_file)
        assert s.excerpt in text, s.section_id
        assert stored.loc[s.section_id, "source_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest(), s.section_id


def test_massgov_browser_captures_match_recorded_hashes(root):
    """Mass.gov pages were captured in a browser (scripted downloads get HTTP 403); their bytes must not change."""
    entries = json.loads((root / "data" / "raw" / "policy" / "massgov_capture_manifest.json").read_text(encoding="utf-8"))
    assert len(entries) == 3
    for e in entries:
        assert e["url"].startswith("https://www.mass.gov/")
        assert hashlib.sha256((root / e["file"]).read_bytes()).hexdigest() == e["sha256"], e["file"]


def test_every_policy_source_page_is_in_the_manifest(root):
    """Each knowledge-base section's saved page has a manifest entry (URL, retrieval time, hash)."""
    sections = pd.read_csv(root / "data" / "reference" / "policy_sections.csv")
    files = {e["file"] for e in json.loads((root / "data" / "raw" / "extract_manifest.json").read_text(encoding="utf-8"))}
    missing = {f for f in sections.source_file if f"data/raw/policy/{f}" not in files}
    assert not missing


def test_knowledge_base_coverage_query_counts_every_section(con, root):
    """Q11 lists every topic for both jurisdictions, and its counts add up to the policy_section table."""
    cov = con.execute((root / "sql" / "analysis" / "q11_knowledge_base_coverage.sql").read_text(encoding="utf-8")).df()
    topics = con.execute("SELECT COUNT(*) FROM dim_policy_topic").fetchone()[0]
    assert len(cov) == 2 * topics and set(cov.jurisdiction) == {"Massachusetts", "Boston"}
    assert cov.verified_sections.sum() == con.execute("SELECT COUNT(*) FROM policy_section").fetchone()[0]
    assert (cov.statute_sections + cov.guide_sections == cov.verified_sections).all()


def test_policy_sources_are_official(con):
    hosts = con.execute("SELECT DISTINCT regexp_extract(url, 'https?://([^/]+)', 1) FROM policy_section").fetchall()
    assert {h[0] for h in hosts} <= {"malegislature.gov", "www.mass.gov", "mass.gov", "www.boston.gov", "boston.gov",
                                     "www.hud.gov", "hud.gov"}


@pytest.mark.parametrize("name", ["q1_highest_filing_rates", "q1b_filing_concentration", "q2_affordability_relationship",
                                  "q2b_affordability_correlations", "q2c_income_quartiles", "q2d_model_data", "q3_trend_by_county",
                                  "q3b_statewide_trend", "q4_filing_causes", "q5_source_validation", "q6_unallocated_quality",
                                  "q7_case_outcomes", "q7b_outcomes_by_cause", "q8_legal_representation",
                                  "q8b_money_judgments", "q9_long_run_by_county", "q9b_towns_vs_baseline",
                                  "q10_rental_vacancy", "q11_knowledge_base_coverage"])
def test_analysis_queries_return_rows(con, root, name):
    df = con.execute((root / "sql" / "analysis" / f"{name}.sql").read_text(encoding="utf-8")).df()
    assert len(df) > 0
    assert not df.isna().all(axis=None)


def test_statewide_trend_values(con, root):
    df = con.execute((root / "sql" / "analysis" / "q3b_statewide_trend.sql").read_text(encoding="utf-8")).df()
    by_year = dict(zip(df["year"], df["statewide_filings"]))
    assert by_year[2021] < by_year[2025]           # filings rose after the pandemic period
    assert by_year[2025] == 37886


# ----------------------------------------------------------------------------- outcomes subject area
def test_every_sql_file_is_tested(root):
    tested = {"q1_highest_filing_rates", "q1b_filing_concentration", "q2_affordability_relationship",
              "q2b_affordability_correlations", "q2c_income_quartiles", "q2d_model_data", "q3_trend_by_county", "q3b_statewide_trend",
              "q4_filing_causes", "q5_source_validation", "q6_unallocated_quality", "q7_case_outcomes",
              "q7b_outcomes_by_cause", "q8_legal_representation", "q8b_money_judgments", "q9_long_run_by_county",
              "q9b_towns_vs_baseline", "q10_rental_vacancy", "q11_knowledge_base_coverage"}
    assert {p.stem for p in (root / "sql" / "analysis").glob("*.sql")} == tested


def test_outcome_tables_reconcile_to_report_totals(con):
    rows = con.execute("""
        SELECT s.year_key, s.total_cases, s.disposed_cases, s.not_disposed_cases,
               (SELECT SUM(cases) FROM fact_case_outcomes o WHERE o.year_key = s.year_key) AS outcomes,
               (SELECT SUM(cases) FROM fact_case_representation r WHERE r.year_key = s.year_key AND party_role = 'plaintiff') AS landlords,
               (SELECT SUM(cases) FROM fact_case_representation r WHERE r.year_key = s.year_key AND party_role = 'defendant') AS tenants,
               (SELECT SUM(judgments_with_amount) FROM fact_judgments_by_cause j WHERE j.year_key = s.year_key) AS judgments,
               s.judgments_entered
        FROM fact_outcome_year_summary s ORDER BY 1""").fetchall()
    assert [r[0] for r in rows] == list(range(2018, 2025))
    for year, total, disposed, open_, outcomes, landlords, tenants, judgments, entered in rows:
        assert outcomes == disposed and disposed + open_ == total, year
        assert landlords == total and tenants == total, year
        assert judgments == entered, year


def test_outcome_grain_is_unique_and_complete(con):
    # 7 years x 5 causes x 5 outcomes, every combination present exactly once
    assert con.execute("SELECT COUNT(*), COUNT(DISTINCT (year_key, cause_key, outcome_key)) FROM fact_case_outcomes").fetchone() == (175, 175)
    assert con.execute("SELECT COUNT(*) FROM fact_case_representation").fetchone()[0] == 7 * 2 * 2 * 2
    assert con.execute("SELECT COUNT(*) FROM fact_judgments_by_cause").fetchone()[0] == 7 * 5


def test_town_history_reconciles_and_agrees_with_filing_reports(con):
    rows = con.execute("""SELECT r.year_key, r.parsed_place_total, r.unallocated, SUM(h.filings), r.pct_allocated
                          FROM etl_reconciliation_outcome_reports r JOIN fact_town_filings_history h USING (year_key)
                          GROUP BY 1, 2, 3, 5 ORDER BY 1""").fetchall()
    for year, parsed, unalloc, allocated, pct in rows:
        assert allocated + unalloc == parsed, year
        assert pct >= 96, year                       # the later read locates 96%+ of cases
    r = con.execute("""SELECT CORR(COALESCE(f.filings, 0), COALESCE(h.filings, 0))
                       FROM (SELECT * FROM fact_eviction_filings WHERE year_key = 2024) f
                       FULL JOIN (SELECT * FROM fact_town_filings_history WHERE year_key = 2024) h USING (municipality_key)""").fetchone()[0]
    assert r > 0.99                                  # two reads of the same 2024 cases agree town by town


def test_long_run_view_matches_history(con):
    hist = con.execute("SELECT SUM(filings) FROM fact_town_filings_history WHERE year_key IN (2018, 2019)").fetchone()[0]
    view = con.execute("SELECT SUM(avg_filings_2018_19) FROM vw_town_long_run").fetchone()[0]
    assert view == pytest.approx(hist / 2)
    assert con.execute("SELECT COUNT(*) FROM vw_town_long_run").fetchone()[0] == 351


def test_rental_vacancy_rate_formula(root):
    """R11: recompute Boston's rental vacancy rate from the raw ACS cells."""
    raw = json.loads((root / "data" / "raw" / "acs" / "acs2024_5yr_towns_market.json").read_text(encoding="utf-8"))
    towns = pd.read_csv(root / "data" / "processed" / "acs_towns.csv")
    boston = towns[towns.town_name == "Boston"].iloc[0]
    core = json.loads((root / "data" / "raw" / "acs" / "acs2024_5yr_towns.json").read_text(encoding="utf-8"))
    e = {**core["data"][boston.geoid]["B25003"]["estimate"], **raw["data"][boston.geoid]["B25004"]["estimate"]}
    expected = round(100 * e["B25004002"] / (e["B25003003"] + e["B25004002"] + e["B25004003"]), 1)
    assert boston.rental_vacancy_rate_pct == expected


def test_housing_stock_shares(root, con):
    """R12: recompute Boston's housing-stock shares from the raw ACS cells; every town's shares are consistent."""
    raw = json.loads((root / "data" / "raw" / "acs" / "acs2024_5yr_towns_stock.json").read_text(encoding="utf-8"))
    towns = pd.read_csv(root / "data" / "processed" / "acs_towns.csv")
    boston = towns[towns.town_name == "Boston"].iloc[0]
    u, y = raw["data"][boston.geoid]["B25032"]["estimate"], raw["data"][boston.geoid]["B25036"]["estimate"]
    assert boston.renter_units_2to4_pct == round(100 * (u["B25032016"] + u["B25032017"]) / u["B25032013"], 1)
    assert boston.renter_units_built_1980_later_pct == round(
        100 * sum(y[f"B25036{i:03d}"] for i in range(14, 19)) / y["B25036013"], 1)
    for table in ("fact_housing_affordability", "fact_county_affordability"):
        worst = con.execute(f"""SELECT MAX(renter_units_single_family_pct + renter_units_2to4_pct + renter_units_20plus_pct)
                                FROM {table}""").fetchone()[0]
        assert worst <= 100.2, table                         # the three building-size groups never exceed all homes
    assert con.execute("SELECT COUNT(*) FROM fact_county_affordability WHERE renter_units_built_1980_later_pct IS NULL").fetchone()[0] == 0


def test_acs_renter_totals_agree(root):
    """R12 validation: B25003, B25032 and B25036 report the same renter-occupied total for every geography."""
    for geo in ("towns", "counties", "state"):
        core = json.loads((root / "data" / "raw" / "acs" / f"acs2024_5yr_{geo}.json").read_text(encoding="utf-8"))
        stock = json.loads((root / "data" / "raw" / "acs" / f"acs2024_5yr_{geo}_stock.json").read_text(encoding="utf-8"))
        for gid, v in core["data"].items():
            s = stock["data"][gid]
            assert (v["B25003"]["estimate"]["B25003003"] == s["B25032"]["estimate"]["B25032013"]
                    == s["B25036"]["estimate"]["B25036013"]), gid
    report = json.loads((root / "data" / "processed" / "data_quality_report.json").read_text(encoding="utf-8"))
    assert report["acs_renter_totals_agree_b25003_b25032_b25036"] is True

