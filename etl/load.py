"""LOAD step: build the DuckDB warehouse (warehouse/housing_navigator.duckdb) from data/processed.

Run:  python etl/load.py
The database is rebuilt from scratch each run (idempotent), then validated:
row counts, primary keys, foreign keys and statewide totals are checked and the
results written to data/processed/load_validation.json.
"""
from __future__ import annotations

import csv
import json
import pathlib

import duckdb
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
DB = ROOT / "warehouse" / "housing_navigator.duckdb"
ACS_RELEASE = "ACS 2020-2024 5-year"

TOPICS = [
    (1, "notice_to_quit", "Notices to quit"),
    (2, "court_process", "The eviction court process"),
    (3, "tenant_defenses", "Tenant defenses and more time"),
    (4, "rental_assistance", "Rental assistance (RAFT) protections"),
    (5, "retaliation", "Retaliation protections"),
    (6, "security_deposits", "Security deposits"),
    (7, "getting_help", "Where to get help"),
    (8, "repairs", "Repairs and housing conditions"),
]
CAUSES = {"Non-payment": "tenant-fault", "Cause": "tenant-fault", "No Fault": "no-fault",
          "Foreclosure": "other", "Unknown/Other": "other"}
# Outcome groups exactly as the outcome reports define them (court record term -> report category)
OUTCOMES = [
    (1, "Mediated", "Agreement for Judgment; Agreement",
     "Landlord and tenant signed an agreement, often in court mediation; the tenant may be able to stay if its terms are met."),
    (2, "Dismissed", "Stipulation of Dismissal; Voluntary Dismissal; Dismissal",
     "The case was dropped, usually because the money was paid or the problem was fixed."),
    (3, "Defaulted", "Judgment by Default",
     "The tenant did not answer or come to court, so the landlord won without a hearing."),
    (4, "Heard", "Findings; Order; Disposed",
     "A judge decided the case after hearing both sides."),
    (5, "Other", "(docket entry not recognized by the source)",
     "The court record did not fit the groups above."),
]


def era(year: int) -> str:
    if year <= 2019:
        return "pre-pandemic baseline"
    if year == 2020:
        return "pandemic moratorium year"
    return "pandemic recovery period" if year <= 2022 else "recent period"


def size_band(pop: float) -> str:
    if pop >= 100_000:
        return "100k+"
    if pop >= 35_000:
        return "35k-100k"
    if pop >= 10_000:
        return "10k-35k"
    return "under 10k"


def main() -> None:
    DB.parent.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = duckdb.connect(str(DB))
    con.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))

    towns = pd.read_csv(PROC / "acs_towns.csv")
    counties = pd.read_csv(PROC / "acs_counties.csv")
    mapc = pd.read_csv(PROC / "mapc_filings_2022h1.csv")
    with open(ROOT / "data/reference/place_to_town_crosswalk.csv", encoding="utf-8") as f:
        xwalk = {r["place_name"]: r["town_name"] for r in csv.DictReader(f)}
    mapc["town_name"] = mapc["place_name"].map(lambda p: xwalk.get(p) or p)

    # ---- dimensions
    dim_county = counties[["county_name"]].sort_values("county_name").reset_index(drop=True)
    dim_county.insert(0, "county_key", range(1, len(dim_county) + 1))
    con.register("dim_county_df", dim_county)
    con.execute("INSERT INTO dim_county SELECT county_key, county_name FROM dim_county_df")
    ckey = dict(zip(dim_county["county_name"], dim_county["county_key"]))

    mapc_type = dict(zip(mapc["town_name"], mapc["community_type"]))
    dm = towns.sort_values("town_name").reset_index(drop=True)
    dim_muni = pd.DataFrame({
        "municipality_key": range(1, len(dm) + 1),
        "town_name": dm["town_name"],
        "town_type": dm["town_type"],
        "county_key": dm["county_name"].map(ckey),
        "census_geoid": dm["geoid"],
        "size_band": dm["population"].map(size_band),
        "mapc_community_type": dm["town_name"].map(mapc_type),
    })
    con.register("dim_muni_df", dim_muni)
    con.execute("INSERT INTO dim_municipality SELECT * FROM dim_muni_df")
    mkey = dict(zip(dim_muni["town_name"], dim_muni["municipality_key"]))

    recon = pd.read_csv(PROC / "reconciliation.csv")
    osum = pd.read_csv(PROC / "outcome_report_summary.csv")
    periods = pd.concat([osum[["year", "period_start", "period_end"]], recon[["year", "period_start", "period_end"]]])
    for r in periods.drop_duplicates("year").sort_values("year").itertuples():
        con.execute("INSERT INTO dim_year VALUES (?, ?, ?, ?, ?, ?)",
                    [r.year, r.period_start, r.period_end, era(r.year), r.year in set(recon["year"]), r.year in set(osum["year"])])
    for r in recon.itertuples():
        con.execute("INSERT INTO etl_reconciliation VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [r.year, r.total_cases, r.parsed_place_total, r.allocated_to_towns, r.unallocated,
                     r.difference_vs_page_total, r.pct_allocated])
    for r in osum.itertuples():
        con.execute("INSERT INTO etl_reconciliation_outcome_reports VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [r.year, r.total_cases, r.parsed_place_total, r.allocated_to_towns, r.unallocated,
                     r.difference_vs_page_total, r.pct_allocated])
    for i, (name, grp) in enumerate(CAUSES.items(), start=1):
        con.execute("INSERT INTO dim_filing_cause VALUES (?, ?, ?)", [i, name, grp])
    con.executemany("INSERT INTO dim_case_outcome VALUES (?, ?, ?, ?)", OUTCOMES)
    con.executemany("INSERT INTO dim_policy_topic VALUES (?, ?, ?)", TOPICS)

    # ---- facts
    ty = pd.read_csv(PROC / "eviction_town_year.csv")
    ty["municipality_key"] = ty["town_name"].map(mkey)
    assert ty["municipality_key"].notna().all(), "every allocated filing must match a dimension row"
    con.register("ty_df", ty)
    con.execute("INSERT INTO fact_eviction_filings SELECT municipality_key, year, filings, source_place_names FROM ty_df")

    fa = towns.assign(municipality_key=towns["town_name"].map(mkey), acs_release=ACS_RELEASE)
    con.register("fa_df", fa)
    con.execute("""INSERT INTO fact_housing_affordability
        SELECT municipality_key, acs_release, population, occupied_households, renter_households, renter_share_pct,
               median_gross_rent, median_renter_income, rent_burden_30plus_pct, rent_burden_50plus_pct, rent_to_income_pct,
               median_rent_pct_of_income, median_household_income, poverty_rate_pct, housing_units, vacant_for_rent,
               rental_vacancy_rate_pct, renter_units_single_family_pct, renter_units_2to4_pct, renter_units_20plus_pct,
               renter_units_built_1980_later_pct
        FROM fa_df""")

    cy = pd.read_csv(PROC / "eviction_county_year.csv")
    cy["county_key"] = cy["county_name"].map(ckey)
    assert cy["county_key"].notna().all()
    con.register("cy_df", cy)
    con.execute("INSERT INTO fact_county_filings SELECT county_key, year, filings FROM cy_df")

    ca = counties.assign(county_key=counties["county_name"].map(ckey), acs_release=ACS_RELEASE)
    con.register("ca_df", ca)
    con.execute("""INSERT INTO fact_county_affordability SELECT county_key, acs_release, renter_households,
                   median_gross_rent, median_renter_income, rent_burden_30plus_pct, rent_burden_50plus_pct,
                   median_rent_pct_of_income, median_household_income, poverty_rate_pct, rental_vacancy_rate_pct,
                   renter_units_single_family_pct, renter_units_2to4_pct, renter_units_20plus_pct,
                   renter_units_built_1980_later_pct FROM ca_df""")

    cause = pd.read_csv(PROC / "eviction_cause_year.csv")
    cause_key = {n: i for i, n in enumerate(CAUSES, start=1)}
    cause["cause_key"] = cause["filing_cause"].map(cause_key)
    assert cause["cause_key"].notna().all()
    con.register("cause_df", cause)
    con.execute("INSERT INTO fact_statewide_filings_by_cause SELECT cause_key, year, filings FROM cause_df")

    # ---- outcomes subject area
    hist = pd.read_csv(PROC / "outcome_town_year.csv")
    hist["municipality_key"] = hist["town_name"].map(mkey)
    assert hist["municipality_key"].notna().all(), "every allocated outcome-report filing must match a town"
    con.register("hist_df", hist)
    con.execute("INSERT INTO fact_town_filings_history SELECT municipality_key, year, filings, source_place_names FROM hist_df")

    okey = {o[1]: o[0] for o in OUTCOMES}
    oc = pd.read_csv(PROC / "outcome_by_cause.csv")
    oc["cause_key"], oc["outcome_key"] = oc["filing_cause"].map(cause_key), oc["outcome"].map(okey)
    assert oc[["cause_key", "outcome_key"]].notna().all().all()
    con.register("oc_df", oc)
    con.execute("INSERT INTO fact_case_outcomes SELECT year, cause_key, outcome_key, cases FROM oc_df")

    rep = pd.read_csv(PROC / "outcome_representation.csv")
    con.register("rep_df", rep)
    con.execute("INSERT INTO fact_case_representation SELECT year, party_role, party_type, has_attorney, cases FROM rep_df")

    jd = pd.read_csv(PROC / "outcome_judgments.csv")
    jd["cause_key"] = jd["filing_cause"].map(cause_key)
    assert jd["cause_key"].notna().all()
    con.register("jd_df", jd)
    con.execute("""INSERT INTO fact_judgments_by_cause SELECT year, cause_key, judgments_with_amount, total_amount_usd,
                   avg_amount_usd, max_amount_usd FROM jd_df""")

    con.register("osum_df", osum)
    con.execute("""INSERT INTO fact_outcome_year_summary SELECT year, total_cases, disposed_cases, not_disposed_cases,
                   judgments_entered, judgments_inferred, no_judgment, judgments_for_plaintiff, judgments_for_defendant,
                   judgments_party_unknown FROM osum_df""")

    un = pd.read_csv(PROC / "eviction_unallocated_year.csv")
    con.register("un_df", un)
    con.execute("INSERT INTO fact_unallocated_filings SELECT year, match_type, filings FROM un_df")

    pol = pd.read_csv(PROC / "policy_sections_verified.csv")
    tkey = {t[1]: t[0] for t in TOPICS}
    pol["topic_key"] = pol["topic"].map(tkey)
    assert pol["topic_key"].notna().all()
    con.register("pol_df", pol)
    con.execute("""INSERT INTO policy_section SELECT section_id, topic_key, jurisdiction, title, publisher, url,
                   section_locator, excerpt, plain_language_summary, conditions, keywords, source_sha256,
                   retrieved_at, review_status FROM pol_df""")

    mapc["municipality_key"] = mapc["town_name"].map(mkey)
    con.register("mapc_df", mapc)
    con.execute("""INSERT INTO ref_mapc_filings_2022h1 SELECT municipality_key, place_name, community_type,
                   filings_2022h1, renter_units, filing_rate_per_1000 FROM mapc_df""")

    # ---- validation
    checks = {
        "row_counts": {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in [
            "dim_county", "dim_municipality", "dim_year", "dim_filing_cause", "dim_case_outcome", "dim_policy_topic",
            "fact_eviction_filings", "fact_housing_affordability", "fact_county_filings",
            "fact_county_affordability", "fact_statewide_filings_by_cause", "fact_unallocated_filings",
            "fact_town_filings_history", "fact_case_outcomes", "fact_case_representation",
            "fact_judgments_by_cause", "fact_outcome_year_summary",
            "policy_section", "ref_mapc_filings_2022h1", "etl_reconciliation", "etl_reconciliation_outcome_reports"]},
        "town_fact_total_equals_processed_csv": int(con.execute("SELECT SUM(filings) FROM fact_eviction_filings").fetchone()[0]) == int(ty["filings"].sum()),
        "orphan_fact_rows": con.execute("""SELECT COUNT(*) FROM fact_eviction_filings f
                                           LEFT JOIN dim_municipality m USING (municipality_key)
                                           WHERE m.municipality_key IS NULL""").fetchone()[0],
        "allocated_plus_unallocated_by_year": con.execute("""
            SELECT y.year_key, SUM(f.filings) + (SELECT SUM(filings) FROM fact_unallocated_filings u WHERE u.year_key = y.year_key) AS total,
                   (SELECT parsed_place_total FROM etl_reconciliation r WHERE r.year_key = y.year_key) AS expected
            FROM dim_year y JOIN fact_eviction_filings f USING (year_key) GROUP BY y.year_key ORDER BY 1""").fetchall(),
        "mapc_rows_unmatched_to_town": int(mapc["municipality_key"].isna().sum()),
        "outcomes_equal_disposed_cases_by_year": con.execute("""
            SELECT s.year_key, SUM(o.cases) = s.disposed_cases FROM fact_outcome_year_summary s
            JOIN fact_case_outcomes o USING (year_key) GROUP BY s.year_key, s.disposed_cases ORDER BY 1""").fetchall(),
        "representation_equals_total_cases_by_year": con.execute("""
            SELECT s.year_key, BOOL_AND(r.total = s.total_cases) FROM fact_outcome_year_summary s
            JOIN (SELECT year_key, party_role, SUM(cases) AS total FROM fact_case_representation GROUP BY 1, 2) r USING (year_key)
            GROUP BY s.year_key ORDER BY 1""").fetchall(),
        "history_allocated_plus_unallocated_by_year": con.execute("""
            SELECT r.year_key, SUM(h.filings) + r.unallocated = r.parsed_place_total FROM etl_reconciliation_outcome_reports r
            JOIN fact_town_filings_history h USING (year_key) GROUP BY r.year_key, r.unallocated, r.parsed_place_total ORDER BY 1""").fetchall(),
        "town_counts_agree_2024_filing_vs_outcome_report_r": round(con.execute("""
            SELECT CORR(COALESCE(f.filings, 0), COALESCE(h.filings, 0)) FROM
            (SELECT * FROM fact_eviction_filings WHERE year_key = 2024) f
            FULL JOIN (SELECT * FROM fact_town_filings_history WHERE year_key = 2024) h USING (municipality_key)""").fetchone()[0], 4),
    }
    (PROC / "load_validation.json").write_text(json.dumps(checks, indent=2, default=str), encoding="utf-8")
    con.close()
    print(json.dumps(checks, indent=2, default=str))


if __name__ == "__main__":
    main()
