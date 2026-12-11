"""TRANSFORM step: clean, standardize and integrate the raw snapshots.

Input : data/raw/**           (from etl/extract.py)
        data/reference/**     (team-maintained crosswalk and policy section list)
Output: data/processed/*.csv  (tidy, typed tables ready to load into DuckDB)
        data/processed/data_quality_report.json

Cleaning / transformation rules (documented in the report, section 4):
  R1  Parse the fixed-width text tables from each yearly filings page.
  R2  Trim whitespace and normalise capitalisation of place names ("DORCHESTER" -> "Dorchester").
  R3  Merge duplicate place rows created by R2 (sum counts).
  R4  Match place names to the 351 legal cities/towns from the Census (exact, case-insensitive).
  R5  Otherwise map villages / neighbourhoods / spellings with the reviewed crosswalk.
  R6  Keep unmappable rows (blank city, markup artefacts, ambiguous or out-of-state places)
      as explicit "unallocated" rows so statewide totals still reconcile.
  R7  Reconcile: allocated + unallocated == page "Total Cases" (tolerance reported).
  R8  ACS: convert to numbers, derive renter share, rent-burden %, rent-to-income ratio.
  R9  Policy sections: verify every quoted excerpt appears verbatim in the saved official page,
      store a SHA-256 of the source text; reject any section whose excerpt is not found.
  R10 Outcome reports (2018-2024): parse the outcome, representation, judgment and disposition
      tables; apply R2-R6 to their town table; reconcile each table to the report's own totals
      (outcomes = disposed cases, representation = total cases) and fail the run on any mismatch.
  R11 ACS rental market: rental vacancy rate = vacant for rent / (renter households + vacant for rent
      + rented not occupied); poverty rate = people below poverty / people with poverty status known.
  R12 ACS rental housing stock: shares of renter-occupied homes by building size (B25032: single-family,
      2-4 units, 20+ units) and by age (B25036: built 1980 or later), each / all renter-occupied homes.
      Validation: the renter-occupied totals of B25003, B25032 and B25036 must agree for every geography.
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import pathlib
import re

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REF = ROOT / "data" / "reference"
OUT = ROOT / "data" / "processed"
YEARS = [2021, 2022, 2023, 2024, 2025]
OUTCOME_YEARS = [2018, 2019, 2020, 2021, 2022, 2023, 2024]
OUTCOMES = ["Dismissed", "Defaulted", "Mediated", "Heard", "Other"]
MANIFEST = {m["file"]: m for m in json.loads((RAW / "extract_manifest.json").read_text(encoding="utf-8"))}


# ----------------------------------------------------------------------------- helpers
def page_text(path: pathlib.Path) -> str:
    t = path.read_text(encoding="utf-8", errors="ignore")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", t))


def flat_text(path: pathlib.Path) -> str:
    t = path.read_text(encoding="utf-8", errors="ignore")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def table_after(txt: str, header_regex: str, row_regex: str) -> list[tuple]:
    """Return rows of the fixed-width table that follows a header (R1)."""
    m = re.search(header_regex, txt)
    if not m:
        return []
    rows: list[tuple] = []
    for line in txt[m.end():].splitlines():
        if not line.strip():
            if rows:
                break
            continue
        mm = re.match(row_regex, line)
        if not mm:
            if rows:
                break
            continue
        rows.append(mm.groups())
    return rows


def num(s: str) -> int:
    return int(s.replace(",", ""))


def normalise_place(name: str) -> str:  # R2
    name = re.sub(r"\s+", " ", name.strip())
    return name.title() if name.isupper() and len(name) > 3 else name


# ----------------------------------------------------------------------------- ACS
def load_acs() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    def rows(fname: str) -> list[dict]:
        out = []
        for f in (fname, fname.replace(".json", "_market.json"), fname.replace(".json", "_stock.json")):  # core + market + stock
            d = json.loads((RAW / "acs" / f).read_text(encoding="utf-8"))
            for gid, g in d["geography"].items():
                if gid == "04000US25" and not f.startswith("acs2024_5yr_state"):
                    continue
                e = {k: v for t in d["data"][gid].values() for k, v in t["estimate"].items()}
                out.append({"geoid": gid, "name": g["name"], **e})
        merged: dict[str, dict] = {}
        for r in out:
            merged.setdefault(r["geoid"], {}).update(r)
        return list(merged.values())

    def derive(df: pd.DataFrame) -> pd.DataFrame:  # R8
        bad = df[(df["B25003003"] != df["B25032013"]) | (df["B25003003"] != df["B25036013"])]
        if len(bad):  # R12 validation: three tables, one renter-occupied total
            raise SystemExit(f"R12: renter totals differ between B25003, B25032 and B25036 for {list(bad['name'])[:5]}")
        computed = df["B25070001"] - df["B25070011"]
        burdened = df[["B25070007", "B25070008", "B25070009", "B25070010"]].sum(axis=1)
        return pd.DataFrame({
            "geoid": df["geoid"],
            "population": df["B01003001"],
            "occupied_households": df["B25003001"],
            "renter_households": df["B25003003"],
            "renter_share_pct": (100 * df["B25003003"] / df["B25003001"]).round(1),
            "median_gross_rent": df["B25064001"],
            "median_renter_income": df["B25119003"],
            "rent_burden_30plus_pct": (100 * burdened / computed).round(1),
            "rent_burden_50plus_pct": (100 * df["B25070010"] / computed).round(1),
            "rent_to_income_pct": (100 * 12 * df["B25064001"] / df["B25119003"]).round(1),
            # R11 rental-market context
            "median_household_income": df["B19013001"],
            "poverty_rate_pct": (100 * df["B17001002"] / df["B17001001"]).round(1),
            "housing_units": df["B25002001"],
            "vacant_for_rent": df["B25004002"],
            "rental_vacancy_rate_pct": (100 * df["B25004002"] / (df["B25003003"] + df["B25004002"] + df["B25004003"])).round(1),
            "median_rent_pct_of_income": df["B25071001"],  # Census-published median of each household's own ratio
            # R12 rental housing stock (renter-occupied homes only)
            "renter_units_single_family_pct": (100 * (df["B25032014"] + df["B25032015"]) / df["B25032013"]).round(1),
            "renter_units_2to4_pct": (100 * (df["B25032016"] + df["B25032017"]) / df["B25032013"]).round(1),
            "renter_units_20plus_pct": (100 * (df["B25032020"] + df["B25032021"]) / df["B25032013"]).round(1),
            "renter_units_built_1980_later_pct": (100 * df[[f"B25036{i:03d}" for i in range(14, 19)]].sum(axis=1)
                                                  / df["B25036013"]).round(1),
        })

    towns = pd.DataFrame(rows("acs2024_5yr_towns.json"))
    parsed = towns["name"].str.extract(r"^(?P<town_name>.+?) (?P<town_type>Town city|city|town), (?P<county_name>.+?) County, MA$")
    towns = pd.concat([parsed, derive(towns)], axis=1)
    towns["town_type"] = towns["town_type"].map({"Town city": "city (town form)", "city": "city", "town": "town"})
    counties = pd.DataFrame(rows("acs2024_5yr_counties.json"))
    cparsed = counties["name"].str.extract(r"^(?P<county_name>.+?) County, MA$")
    counties = pd.concat([cparsed, derive(counties)], axis=1)
    state = derive(pd.DataFrame(rows("acs2024_5yr_state.json"))).iloc[0].to_dict()
    for col in ["median_gross_rent", "median_renter_income", "median_household_income", "median_rent_pct_of_income"]:  # suppressed/zero medians -> null
        towns.loc[towns[col] <= 0, col] = pd.NA
    return towns, counties, state


# ----------------------------------------------------------------------------- evictions
MUNI_TABLE = (r"Municipality\s+Residents\s+Count", r"^\s*(.+?)\s{2,}([\d,]+)\s+([\d,]+)\s*$")


def allocate_places(txt: str, year: int, town_lookup: dict, xwalk: dict, unmatched: list) -> list[dict]:
    """R2-R6: merge spelling variants, then match each place to a legal town or keep it unallocated."""
    merged: dict[str, int] = {}
    for name, _rate, count in table_after(txt, *MUNI_TABLE):
        key = normalise_place(name)
        merged[key] = merged.get(key, 0) + num(count)  # R3
    rows = []
    for place, count in merged.items():
        low = place.lower()
        if low in town_lookup:  # R4
            town, mtype, note = town_lookup[low], "exact", ""
        elif low in xwalk:  # R5 / R6
            x = xwalk[low]
            town, mtype, note = (x["town_name"] or None), x["match_type"], x["note"]
        else:
            town, mtype, note = None, "unmatched", "Not in crosswalk; needs review"
            unmatched.append({"year": year, "place_name": place, "filings": count})
        rows.append({"year": year, "place_name": place, "town_name": town, "match_type": mtype,
                     "filings": count, "note": note})
    return rows


def crosswalk() -> dict:
    return {r["place_name"].lower(): r for r in csv.DictReader(open(REF / "place_to_town_crosswalk.csv", encoding="utf-8"))}


def parse_eviction_pages(town_names: set[str]) -> dict:
    xwalk = crosswalk()
    town_lookup = {t.lower(): t for t in town_names}
    place_rows, county_rows, cause_rows, totals, unmatched = [], [], [], [], []

    for y in YEARS:
        f = RAW / "evictions" / f"filings_{y}.html"
        txt = page_text(f)
        total = num(re.search(r"Total Cases:\s*([\d,]+)", txt).group(1))
        start = re.search(r"Search Period Start:\s*([\d-]+)", txt).group(1)
        end = re.search(r"Search Period End:\s*([\d-]+)", txt).group(1)
        totals.append({"year": y, "period_start": start, "period_end": end, "total_cases": total})
        place_rows += allocate_places(txt, y, town_lookup, xwalk, unmatched)

        for county, _rate, count in table_after(txt, r"County\s+Renter Households\s+Count", r"^\s*([A-Za-z ]+?)\s{2,}([\d,]+)\s+([\d,]+)\s*$"):
            county_rows.append({"year": y, "county_name": county.strip(), "filings": num(count)})

        for cause, count, _pct in table_after(txt, r"Initiating Action\s+Count\s+Percent", r"^\s*(.+?)\s{2,}([\d,]+)\s+([\d.]+)%\s*$"):
            cause_rows.append({"year": y, "filing_cause": cause.strip(), "filings": num(count)})

    places = pd.DataFrame(place_rows)
    return {"places": places, "counties": pd.DataFrame(county_rows), "causes": pd.DataFrame(cause_rows),
            "totals": pd.DataFrame(totals), "unmatched": pd.DataFrame(unmatched)}


CAUSE_NAMES = {"cause": "Cause", "foreclosure": "Foreclosure", "no fault": "No Fault",
               "non-payment": "Non-payment", "unknown/other": "Unknown/Other"}


def parse_outcome_reports(town_names: set[str]) -> dict:
    """R10: one annual outcome report per filing year (cases re-read ~18 months after filing)."""
    xwalk = crosswalk()
    town_lookup = {t.lower(): t for t in town_names}
    places, summary, outcomes, rep, judg, unmatched, problems = [], [], [], [], [], [], []
    n = r"([\d,]+)"
    for y in OUTCOME_YEARS:
        txt = page_text(RAW / "evictions" / f"outcomes_{y}.html")
        grab = lambda pat: num(re.search(pat, txt).group(1))  # noqa: E731
        row = {"year": y,
               "period_start": re.search(r"Search Period Start:\s*([\d-]+)", txt).group(1),
               "period_end": re.search(r"Search Period End:\s*([\d-]+)", txt).group(1),
               "total_cases": grab(r"Total Cases:\s*" + n),
               "disposed_cases": grab(r"\nDisposed\s+" + n + r"\s+[\d.]+%"),
               "not_disposed_cases": grab(r"Ongoing/Error\s+" + n),
               "judgments_entered": grab(r"Judgment entered\s+" + n),
               "judgments_inferred": grab(r"Judgment inferred\s+" + n),
               "no_judgment": grab(r"No judgment\s+" + n),
               "judgments_for_plaintiff": grab(r"\nplaintiff\s+" + n),
               "judgments_for_defendant": grab(r"\ndefendant\s+" + n),
               "judgments_party_unknown": grab(r"\nunknown\s+" + n)}
        summary.append(row)
        places += allocate_places(txt, y, town_lookup, xwalk, unmatched)

        for cause, *counts in table_after(txt, r"Outcome by reason:\s*\n\s*Dismissed\s+Defaulted\s+Mediated\s+Heard\s+Other\s*\n",
                                          r"^\s*(.+?)\s{2,}" + r"\s+".join([n] * 5) + r"\s*$"):
            for outcome, c in zip(OUTCOMES, counts):
                outcomes.append({"year": y, "filing_cause": CAUSE_NAMES[cause.strip().lower()], "outcome": outcome, "cases": num(c)})

        for role in ("Plaintiff", "Defendant"):
            for req, with_att, pro_se, _tot in table_after(txt, role + r" Representation[\s\S]*?\(n\)\s+Has Attorney\s+Pro Se\s+Total\s*\n",
                                                          r"^\s*(Required|Optional)\s+" + r"\s+".join([n] * 3) + r"\s*$"):
                ptype = "corporate entity" if req == "Required" else "natural person"
                rep.append({"year": y, "party_role": role.lower(), "party_type": ptype, "has_attorney": True, "cases": num(with_att)})
                rep.append({"year": y, "party_role": role.lower(), "party_type": ptype, "has_attorney": False, "cases": num(pro_se)})

        for cause, cnt, _pct, _mn, mx, avg, _sd, tot in table_after(
                txt, r"Judgments by reason, where dollar figures are known, as a percent of disposed cases:\s*\n.*Total\s*\n",
                r"^\s*(Cause|Foreclosure|No fault|Non-payment|Unknown/Other)\s+" + n + r"\s+([\d.]+)%\s+" + r"\s+".join([n] * 5) + r"\s*$"):
            judg.append({"year": y, "filing_cause": CAUSE_NAMES[cause.lower()], "judgments_with_amount": num(cnt),
                         "total_amount_usd": num(tot), "avg_amount_usd": num(avg), "max_amount_usd": num(mx)})

        # R10 reconciliation against the report's own totals
        o = sum(r["cases"] for r in outcomes if r["year"] == y)
        r_ = {role: sum(r["cases"] for r in rep if r["year"] == y and r["party_role"] == role) for role in ("plaintiff", "defendant")}
        j = sum(r["judgments_with_amount"] for r in judg if r["year"] == y)
        for label, got, want in (("outcomes = disposed", o, row["disposed_cases"]),
                                 ("plaintiff representation = total", r_["plaintiff"], row["total_cases"]),
                                 ("defendant representation = total", r_["defendant"], row["total_cases"]),
                                 ("judgments by cause = judgments entered", j, row["judgments_entered"]),
                                 ("disposed + not disposed = total", row["disposed_cases"] + row["not_disposed_cases"], row["total_cases"])):
            if got != want:
                problems.append(f"{y}: {label} ({got} vs {want})")
    if problems:
        raise SystemExit("Outcome report tables do not reconcile: " + "; ".join(problems))
    return {"places": pd.DataFrame(places), "summary": pd.DataFrame(summary), "outcomes": pd.DataFrame(outcomes),
            "representation": pd.DataFrame(rep), "judgments": pd.DataFrame(judg), "unmatched": pd.DataFrame(unmatched)}


def parse_mapc() -> pd.DataFrame:
    df = pd.read_csv(RAW / "evictions" / "mapc_filings_2022H1.csv", thousands=",")
    df.columns = ["place_name", "community_type", "county_name", "filings_2022h1", "renter_units", "filing_rate_per_1000"]
    df["place_name"] = df["place_name"].str.strip()
    return df


# ----------------------------------------------------------------------------- policy
def build_policy() -> tuple[pd.DataFrame, list[dict]]:
    rows, rejected = [], []
    with open(REF / "policy_sections.csv", encoding="utf-8") as f:
        sections = list(csv.DictReader(f))
    for r in sections:
        src = RAW / "policy" / r["source_file"]
        text = flat_text(src)
        if r["excerpt"] not in text:  # R9
            rejected.append({"section_id": r["section_id"], "reason": "excerpt not found verbatim in saved source"})
            continue
        m = MANIFEST.get(src.relative_to(ROOT).as_posix(), {})
        rows.append({**r,
                     "source_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                     "retrieved_at": m.get("retrieved_at", "unknown"),
                     "review_status": "reviewed_and_accepted"})
    return pd.DataFrame(rows), rejected


# ----------------------------------------------------------------------------- main
def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    towns, counties, state = load_acs()
    ev = parse_eviction_pages(set(towns["town_name"]))
    oc = parse_outcome_reports(set(towns["town_name"]))
    mapc = parse_mapc()
    policy, rejected = build_policy()

    places = ev["places"]
    allocated = places[places["town_name"].notna()]
    town_year = (allocated.groupby(["year", "town_name"], as_index=False)
                 .agg(filings=("filings", "sum"), source_place_names=("place_name", "nunique")))
    unalloc = (places[places["town_name"].isna()].groupby(["year", "match_type"], as_index=False)["filings"].sum())

    # R7 reconciliation
    recon = ev["totals"].copy()
    recon["parsed_place_total"] = recon["year"].map(places.groupby("year")["filings"].sum())
    recon["allocated_to_towns"] = recon["year"].map(allocated.groupby("year")["filings"].sum())
    recon["unallocated"] = recon["parsed_place_total"] - recon["allocated_to_towns"]
    recon["difference_vs_page_total"] = recon["total_cases"] - recon["parsed_place_total"]
    recon["pct_allocated"] = (100 * recon["allocated_to_towns"] / recon["total_cases"]).round(1)
    recon["county_table_total"] = recon["year"].map(ev["counties"].groupby("year")["filings"].sum())

    # R10 outcome reports: town history (same R2-R6 rules) and reconciliation per report
    oplaces = oc["places"]
    oalloc = oplaces[oplaces["town_name"].notna()]
    history = (oalloc.groupby(["year", "town_name"], as_index=False)
               .agg(filings=("filings", "sum"), source_place_names=("place_name", "nunique")))
    osum = oc["summary"].copy()
    osum["parsed_place_total"] = osum["year"].map(oplaces.groupby("year")["filings"].sum())
    osum["allocated_to_towns"] = osum["year"].map(oalloc.groupby("year")["filings"].sum())
    osum["unallocated"] = osum["parsed_place_total"] - osum["allocated_to_towns"]
    osum["difference_vs_page_total"] = osum["total_cases"] - osum["parsed_place_total"]
    osum["pct_allocated"] = (100 * osum["allocated_to_towns"] / osum["total_cases"]).round(1)

    oplaces.to_csv(OUT / "outcome_place_year_clean.csv", index=False)
    history.to_csv(OUT / "outcome_town_year.csv", index=False)
    osum.to_csv(OUT / "outcome_report_summary.csv", index=False)
    oc["outcomes"].to_csv(OUT / "outcome_by_cause.csv", index=False)
    oc["representation"].to_csv(OUT / "outcome_representation.csv", index=False)
    oc["judgments"].to_csv(OUT / "outcome_judgments.csv", index=False)
    towns.to_csv(OUT / "acs_towns.csv", index=False)
    counties.to_csv(OUT / "acs_counties.csv", index=False)
    places.to_csv(OUT / "eviction_place_year_clean.csv", index=False)
    town_year.to_csv(OUT / "eviction_town_year.csv", index=False)
    ev["counties"].to_csv(OUT / "eviction_county_year.csv", index=False)
    ev["causes"].to_csv(OUT / "eviction_cause_year.csv", index=False)
    unalloc.to_csv(OUT / "eviction_unallocated_year.csv", index=False)
    recon.to_csv(OUT / "reconciliation.csv", index=False)
    mapc.to_csv(OUT / "mapc_filings_2022h1.csv", index=False)
    policy.to_csv(OUT / "policy_sections_verified.csv", index=False)

    report = {
        "acs_release": "ACS 2024 5-year (2020-2024)",
        "acs_towns": int(len(towns)),
        "acs_towns_missing_median_rent": int(towns["median_gross_rent"].isna().sum()),
        "acs_renter_totals_agree_b25003_b25032_b25036": True,   # R12 validation; the run stops on any difference
        "state_benchmarks": {k: (None if pd.isna(v) else float(v)) for k, v in state.items() if k != "geoid"},
        "eviction_years": YEARS,
        "raw_place_rows": int(len(places)),
        "match_type_counts": places.groupby("match_type")["filings"].agg(["count", "sum"]).reset_index().to_dict("records"),
        "unmatched_place_names": ev["unmatched"].to_dict("records"),
        "reconciliation": recon.to_dict("records"),
        "towns_with_filings_any_year": int(town_year["town_name"].nunique()),
        "mapc_rows": int(len(mapc)),
        "outcome_report_years": OUTCOME_YEARS,
        "outcome_report_place_rows": int(len(oplaces)),
        "outcome_report_unmatched_place_names": oc["unmatched"].to_dict("records"),
        "outcome_report_reconciliation": osum[["year", "total_cases", "parsed_place_total", "allocated_to_towns",
                                               "unallocated", "difference_vs_page_total", "pct_allocated"]].to_dict("records"),
        "outcome_report_tables_reconciled": "outcomes = disposed, representation = total cases, judgments by cause = "
                                            "judgments entered, disposed + not disposed = total (all years)",
        "policy_sections_loaded": int(len(policy)),
        "policy_sections_rejected": rejected,
    }
    (OUT / "data_quality_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(recon.to_string(index=False))
    print(osum[["year", "total_cases", "allocated_to_towns", "unallocated", "pct_allocated"]].to_string(index=False))
    print("unmatched place names:", len(ev["unmatched"]) + len(oc["unmatched"]), "| policy loaded:", len(policy), "rejected:", rejected)


if __name__ == "__main__":
    main()
