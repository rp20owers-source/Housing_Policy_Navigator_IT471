"""EXTRACT step: download raw source snapshots into data/raw/.

Run once with internet access:  python etl/extract.py
Refresh one group only:         python etl/extract.py --only outcomes acs_market acs_stock
Every later step (transform, load, dashboard) works offline from these snapshots.
A manifest (data/raw/extract_manifest.json) records URL, retrieval time, size and SHA-256
for every file so the team can show exactly what was collected and when.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import argparse
import json
import pathlib
import time

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
HEADERS = {"User-Agent": "Mozilla/5.0 (IT471 student project data collection)"}

# 1) Eviction filings by municipality / county / cause, compiled from public MassCourts
#    (Massachusetts Trial Court) summary-process records. One page per calendar year.
EVICTION_YEARS = [2021, 2022, 2023, 2024, 2025]
MASSLANDLORDS_URL = "https://masslandlords.net/policy/eviction-data/filings-year-ending-{y}-12-31/"

# 1b) Annual case-OUTCOME reports from the same compiler. Each report re-reads the cases filed in one
#     year about 18 months later, so it adds how cases ended (dismissed, mediated, defaulted, heard),
#     who had a lawyer, money judgments, and a more complete town count. Published for 2018-2024.
OUTCOME_YEARS = [2018, 2019, 2020, 2021, 2022, 2023, 2024]
OUTCOMES_URL = "https://masslandlords.net/policy/eviction-data/outcomes-{y}/"

# 2) Cross-check dataset: MAPC (Metropolitan Area Planning Council) municipal eviction
#    filing rates, Jan-Jun 2022, source credited to the Massachusetts Trial Court.
MAPC_URL = "https://datawrapper.dwcdn.net/azEC6/2/dataset.csv"

# 3) U.S. Census Bureau American Community Survey (ACS) 2020-2024 5-year estimates,
#    served through the Census Reporter API (no API key required).
#    B01003 population | B25003 tenure (renter households) | B25064 median gross rent
#    B25119 median household income by tenure | B25070 gross rent as % of household income
ACS_TABLES = "B01003,B25003,B25064,B25119,B25070"
#    Rental-market context, same release and geographies:
#    B25002 occupancy status | B25004 vacancy status (for rent) | B17001 poverty status | B19013 median household income
#    B25071 median gross rent as a % of household income (the Census Bureau's own rent-to-income measure)
ACS_MARKET_TABLES = "B25002,B25004,B17001,B19013,B25071"
#    Rental housing stock, same release and geographies:
#    B25032 tenure by units in structure | B25036 tenure by year structure built
ACS_STOCK_TABLES = "B25032,B25036"
ACS_URL = "https://api.censusreporter.org/1.0/data/show/acs2024_5yr?table_ids={t}&geo_ids={g}"
ACS_GEOS = {"towns": "060|04000US25", "counties": "050|04000US25", "state": "04000US25"}

# 4) Official eviction-law text for the AI assistant knowledge base (Massachusetts General Laws).
LAW_URLS = {
    "c186_s11": "https://malegislature.gov/Laws/GeneralLaws/PartII/TitleI/Chapter186/Section11",
    "c186_s12": "https://malegislature.gov/Laws/GeneralLaws/PartII/TitleI/Chapter186/Section12",
    "c239_s1": "https://malegislature.gov/Laws/GeneralLaws/PartIII/TitleIII/Chapter239/Section1",
    "c239_s8a": "https://malegislature.gov/Laws/GeneralLaws/PartIII/TitleIII/Chapter239/Section8A",
    "c239_s9": "https://malegislature.gov/Laws/GeneralLaws/PartIII/TitleIII/Chapter239/Section9",
    "c239_s15": "https://malegislature.gov/Laws/GeneralLaws/PartIII/TitleIII/Chapter239/Section15",
    "c186_s14": "https://malegislature.gov/Laws/GeneralLaws/PartII/TitleI/Chapter186/Section14",
    "c186_s15b": "https://malegislature.gov/Laws/GeneralLaws/PartII/TitleI/Chapter186/Section15B",
    "c186_s18": "https://malegislature.gov/Laws/GeneralLaws/PartII/TitleI/Chapter186/Section18",
    "c186_s31": "https://malegislature.gov/Laws/GeneralLaws/PartII/TitleI/Chapter186/Section31",
}
# Official help/referral pages (City of Boston and U.S. HUD) used for "next step" answers.
REFERRAL_URLS = {
    "boston_ohs": "https://www.boston.gov/departments/housing/office-housing-stability",
    "boston_tips_landlord": "https://www.boston.gov/departments/housing/tips-talking-your-landlord",
    "boston_renting": "https://www.boston.gov/renting-boston",
    "hud_massachusetts": "https://www.hud.gov/states/massachusetts",
    "boston_311": "https://www.boston.gov/departments/boston-311",
    "boston_help_housing": "https://www.boston.gov/help-housing",
}
# 5) Mass.gov tenant guides (the proposal's "official housing policy information from Mass.gov").
#    Mass.gov refuses scripted downloads (HTTP 403), so these pages were captured once in a web
#    browser (page text of <main>, whitespace collapsed). They are not re-downloaded: their hashes
#    are checked and their provenance is copied from data/raw/policy/massgov_capture_manifest.json.
MASSGOV_CAPTURES = RAW / "policy" / "massgov_capture_manifest.json"


def carry_over_browser_captures(manifest: list[dict]) -> None:
    for entry in json.loads(MASSGOV_CAPTURES.read_text(encoding="utf-8")):
        data = (ROOT / entry["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise SystemExit(f"{entry['file']} does not match its recorded SHA-256 - re-capture it in a browser")
        manifest.append(entry)
        print(f"kept browser capture {entry['file']} ({len(data):,} bytes, hash checked)")


def fetch(url: str, dest: pathlib.Path, manifest: list[dict]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    dest.write_bytes(resp.content)
    manifest.append({
        "file": dest.relative_to(ROOT).as_posix(),
        "url": url,
        "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "bytes": len(resp.content),
        "sha256": hashlib.sha256(resp.content).hexdigest(),
    })
    print(f"saved {dest.relative_to(ROOT)} ({len(resp.content):,} bytes)")
    time.sleep(1)  # be polite to public servers


GROUPS = ("filings", "outcomes", "mapc", "acs", "acs_market", "acs_stock", "laws", "referrals")


def main(only: set[str] | None = None) -> None:
    """Download every source group (default) or just the groups in `only`, keeping the manifest
    entries of files that were not re-downloaded."""
    want = set(GROUPS) if not only else only
    manifest: list[dict] = []
    if "filings" in want:
        for y in EVICTION_YEARS:
            fetch(MASSLANDLORDS_URL.format(y=y), RAW / "evictions" / f"filings_{y}.html", manifest)
    if "outcomes" in want:
        for y in OUTCOME_YEARS:
            fetch(OUTCOMES_URL.format(y=y), RAW / "evictions" / f"outcomes_{y}.html", manifest)
    if "mapc" in want:
        fetch(MAPC_URL, RAW / "evictions" / "mapc_filings_2022H1.csv", manifest)
    for group, tables, suffix in (("acs", ACS_TABLES, ""), ("acs_market", ACS_MARKET_TABLES, "_market"),
                                  ("acs_stock", ACS_STOCK_TABLES, "_stock")):
        if group in want:
            for name, geo in ACS_GEOS.items():
                fetch(ACS_URL.format(t=tables, g=geo), RAW / "acs" / f"acs2024_5yr_{name}{suffix}.json", manifest)
    if "laws" in want:
        for key, url in LAW_URLS.items():
            fetch(url, RAW / "policy" / f"mgl_{key}.html", manifest)
    if "referrals" in want:
        for key, url in REFERRAL_URLS.items():
            fetch(url, RAW / "policy" / f"ref_{key}.html", manifest)

    path = RAW / "extract_manifest.json"
    if only and path.exists():  # keep provenance of everything not refreshed in this run
        fresh = {m["file"] for m in manifest}
        kept = [m for m in json.loads(path.read_text(encoding="utf-8"))
                if m["file"] not in fresh and not m["file"].startswith("data/raw/policy/massgov_")]
        manifest = kept + manifest
    carry_over_browser_captures(manifest)
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"manifest written: {len(manifest)} files")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Download raw source snapshots into data/raw/.")
    ap.add_argument("--only", nargs="+", choices=GROUPS, help="refresh only these source groups")
    main(set(ap.parse_args().only or []))
