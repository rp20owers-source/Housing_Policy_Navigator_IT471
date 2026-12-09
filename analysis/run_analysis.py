"""Run every business-question query (sql/analysis/*.sql) against the warehouse, read-only.

Outputs
  results/<query>.csv          exact query results used in the report
  results/figures/*.png        static charts for the report and slides
  results/key_findings.json    headline numbers quoted in the report (all computed here, none typed by hand)
  results/q2d_model_*.csv      multivariable affordability model (analysis/affordability_model.py)

Run:  python analysis/run_analysis.py
"""
from __future__ import annotations

import json
import pathlib

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import affordability_model  # noqa: E402  (same folder: analysis/)

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = ROOT / "warehouse" / "housing_navigator.duckdb"
SQL_DIR = ROOT / "sql" / "analysis"
OUT = ROOT / "results"
FIG = OUT / "figures"

BLUE, ORANGE, GREY, DARK = "#2a6fdb", "#e8833a", "#9aa5b1", "#1f2933"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "bold", "axes.titlesize": 11})


def run_queries(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    results = {}
    for path in sorted(SQL_DIR.glob("*.sql")):
        df = con.execute(path.read_text(encoding="utf-8")).df()
        df.to_csv(OUT / f"{path.stem}.csv", index=False)
        results[path.stem] = df
        print(f"{path.stem}: {len(df)} rows")
    return results


def save(fig: plt.Figure, name: str) -> None:
    fig.tight_layout()
    fig.savefig(FIG / name, dpi=180)
    plt.close(fig)


def charts(con: duckdb.DuckDBPyConnection, r: dict[str, pd.DataFrame]) -> None:
    # Q1: top 15 filing rates
    q1 = r["q1_highest_filing_rates"].sort_values("filing_rate_per_1000_renters")
    fig, ax = plt.subplots(figsize=(7.5, 5))
    ax.barh(q1["town_name"], q1["filing_rate_per_1000_renters"], color=BLUE)
    for y, v in enumerate(q1["filing_rate_per_1000_renters"]):
        ax.text(v + 1, y, f"{v:.0f}", va="center", fontsize=8, color=DARK)
    ax.set_xlabel("Eviction filings per 1,000 renter households (2024-2025 average)")
    ax.set_title("Q1. Highest eviction filing rates (towns with 1,000+ renter households)")
    save(fig, "q1_top_filing_rates.png")

    # Q2: scatter + quartiles
    prof = con.execute("""SELECT town_name, renter_households, rent_burden_30plus_pct, filing_rate_per_1000_renters
                          FROM vw_town_profile WHERE renter_households >= 500""").df()
    fig, ax = plt.subplots(figsize=(7.5, 5))
    size = np.clip(prof["renter_households"] / 150, 8, 300)
    ax.scatter(prof["rent_burden_30plus_pct"], prof["filing_rate_per_1000_renters"], s=size, alpha=0.5, color=BLUE, edgecolor="white", linewidth=0.5)
    m, b = np.polyfit(prof["rent_burden_30plus_pct"], prof["filing_rate_per_1000_renters"], 1)
    xs = np.linspace(prof["rent_burden_30plus_pct"].min(), prof["rent_burden_30plus_pct"].max(), 50)
    ax.plot(xs, m * xs + b, color=ORANGE, linewidth=2, label=f"Linear trend (+{m:.2f} per point of burden)")
    for name in ["Boston", "Springfield", "Worcester", "Cambridge", "Randolph", "Lowell"]:
        row = prof[prof["town_name"] == name]
        if not row.empty:
            ax.annotate(name, (row["rent_burden_30plus_pct"].iloc[0], row["filing_rate_per_1000_renters"].iloc[0]),
                        fontsize=7, xytext={"Lowell": (-26, 5), "Worcester": (8, -9)}.get(name, (6, 4)), textcoords="offset points")
    ax.set_xlabel("% of renter households paying 30%+ of income on rent (ACS 2020-2024)")
    ax.set_ylabel("Filings per 1,000 renter households")
    ax.set_title("Q2. Eviction filing rate vs. rent burden (bubble size = renter households)")
    ax.legend(frameon=False)
    save(fig, "q2_burden_scatter.png")

    q2 = r["q2_affordability_relationship"]
    q2c = r["q2c_income_quartiles"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 4))
    labels = [f"Q{int(q)}\n{lo:.0f}-{hi:.0f}%" for q, lo, hi in zip(q2.burden_quartile, q2.burden_from_pct, q2.burden_to_pct)]
    axes[0].bar(labels, q2["pooled_filings_per_1000_renters"], color=BLUE)
    axes[0].set_title("By rent-burden quartile")
    axes[0].set_ylabel("Filings per 1,000 renter households")
    labels = [f"Q{int(q)}\n${lo/1000:.0f}k-{hi/1000:.0f}k" for q, lo, hi in zip(q2c.income_quartile, q2c.income_from, q2c.income_to)]
    axes[1].bar(labels, q2c["pooled_filings_per_1000_renters"], color=ORANGE)
    axes[1].set_title("By median renter income quartile")
    for ax, col in ((axes[0], q2["pooled_filings_per_1000_renters"]), (axes[1], q2c["pooled_filings_per_1000_renters"])):
        for i, v in enumerate(col):
            ax.text(i, v + 0.6, f"{v:.1f}", ha="center", fontsize=8)
    fig.suptitle("Q2. Pooled filing rate by affordability group (towns with 500+ renter households)", fontweight="bold", fontsize=11)
    save(fig, "q2_quartiles.png")

    # Q3: statewide trend + county rates
    t = r["q3b_statewide_trend"]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.plot(t["year"], t["statewide_filings"], marker="o", color=BLUE, linewidth=2)
    for x, y in zip(t["year"], t["statewide_filings"]):
        ax.text(x, y + 700, f"{y:,}", ha="center", fontsize=8)
    ax.set_xticks(t["year"])
    ax.set_ylim(0, t["statewide_filings"].max() * 1.15)
    ax.set_ylabel("Eviction cases filed")
    ax.set_title("Q3. Statewide eviction filings per year, 2021-2025")
    save(fig, "q3_statewide_trend.png")

    c = r["q3_trend_by_county"].sort_values("filings_per_1000_renters_2025")
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.barh(c["county_name"], c["filings_per_1000_renters_2025"], color=BLUE)
    for y, v in enumerate(c["filings_per_1000_renters_2025"]):
        ax.text(v + 0.3, y, f"{v:.1f}", va="center", fontsize=8)
    ax.set_xlabel("Filings per 1,000 renter households, 2025")
    ax.set_title("Q3. 2025 eviction filing rate by county")
    save(fig, "q3_county_rates.png")

    # Q4: causes
    q4 = r["q4_filing_causes"].pivot(index="year", columns="cause_name", values="share_pct").fillna(0)
    order = [c for c in ["Non-payment", "Cause", "No Fault", "Foreclosure", "Unknown/Other"] if c in q4.columns]
    colors = [BLUE, ORANGE, "#47a77a", GREY, "#cbd2d9"]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    left = np.zeros(len(q4))
    for col, colr in zip(order, colors):
        ax.barh(q4.index.astype(str), q4[col], left=left, color=colr, label=col)
        left += q4[col].to_numpy()
    for y, v in enumerate(q4["Non-payment"]):
        ax.text(v / 2, y, f"{v:.0f}%", va="center", ha="center", color="white", fontsize=8, fontweight="bold")
    ax.set_xlabel("Share of statewide filings (%)")
    ax.set_title("Q4. Why evictions are filed (initiating cause)")
    ax.legend(ncol=5, fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.18))
    save(fig, "q4_causes.png")

    # Q7: how cases end, by filing year
    q7 = r["q7_case_outcomes"].pivot(index="year", columns="outcome_name", values="share_of_disposed_pct")
    order = ["Mediated", "Dismissed", "Defaulted", "Heard", "Other"]
    fig, ax = plt.subplots(figsize=(7.5, 4))
    left = np.zeros(len(q7))
    for col, colr in zip(order, [BLUE, "#47a77a", ORANGE, DARK, "#cbd2d9"]):
        ax.barh(q7.index.astype(str), q7[col], left=left, color=colr, label=col)
        for y, (l, v) in enumerate(zip(left, q7[col])):
            if v >= 8:
                ax.text(l + v / 2, y, f"{v:.0f}%", va="center", ha="center", color="white", fontsize=8, fontweight="bold")
        left += q7[col].to_numpy()
    ax.invert_yaxis()
    ax.set_xlabel("Share of disposed cases (%)")
    ax.set_title("Q7. How eviction cases ended, by year filed (2018-2024)")
    ax.legend(ncol=5, fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.18))
    save(fig, "q7_case_outcomes.png")

    # Q8: who has a lawyer
    q8 = r["q8_legal_representation"]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.plot(q8["year"], q8["landlords_with_lawyer_pct"], marker="o", color=BLUE, linewidth=2, label="Landlords with a lawyer")
    ax.plot(q8["year"], q8["tenants_with_lawyer_pct"], marker="o", color=ORANGE, linewidth=2, label="Tenants with a lawyer")
    for x, a_, b_ in zip(q8["year"], q8["landlords_with_lawyer_pct"], q8["tenants_with_lawyer_pct"]):
        ax.text(x, a_ + 3, f"{a_:.0f}%", ha="center", fontsize=8)
        ax.text(x, b_ + 3, f"{b_:.0f}%", ha="center", fontsize=8)
    ax.set_xticks(q8["year"])
    ax.set_ylim(0, 105)
    ax.set_ylabel("% of cases")
    ax.set_title("Q8. Legal representation in eviction cases, by year filed")
    ax.legend(frameon=False, loc="center right")
    save(fig, "q8_representation.png")

    # Q9: long-run change by county (same source for both periods)
    q9 = r["q9_long_run_by_county"]
    q9 = q9[~q9["area"].str.startswith("Massachusetts")].sort_values("pct_change_vs_2018_19")
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.barh(q9["area"], q9["pct_change_vs_2018_19"], color=[ORANGE if v > 0 else BLUE for v in q9["pct_change_vs_2018_19"]])
    for y, v in enumerate(q9["pct_change_vs_2018_19"]):
        ax.text(v + (0.8 if v >= 0 else -0.8), y, f"{v:+.0f}%", va="center", ha="left" if v >= 0 else "right", fontsize=8)
    ax.axvline(0, color=DARK, linewidth=0.8)
    lo, hi = q9["pct_change_vs_2018_19"].min(), q9["pct_change_vs_2018_19"].max()
    ax.set_xlim(lo - 8, hi + 8)
    ax.set_xlabel("Change in yearly filings: 2023-24 average vs 2018-19 average (%)")
    ax.set_title("Q9. Eviction filings vs the pre-pandemic level, by county")
    save(fig, "q9_long_run_by_county.png")


def findings(con: duckdb.DuckDBPyConnection, r: dict[str, pd.DataFrame]) -> dict:
    q1, q1b = r["q1_highest_filing_rates"], r["q1b_filing_concentration"]
    q2, q2b, q2c = r["q2_affordability_relationship"], r["q2b_affordability_correlations"], r["q2c_income_quartiles"]
    q3, q3b, q4 = r["q3_trend_by_county"], r["q3b_statewide_trend"], r["q4_filing_causes"]
    q5 = r["q5_source_validation"].iloc[0]
    top10 = q1b[q1b["town_group"].str.startswith("Top")].iloc[0]
    statewide = con.execute("""SELECT ROUND(1000.0 * SUM(avg_annual_filings_2024_25) / SUM(renter_households), 1)
                               FROM vw_town_profile""").fetchone()[0]
    np25 = q4[(q4.year == 2025) & (q4.cause_name == "Non-payment")].iloc[0]
    np21 = q4[(q4.year == 2021) & (q4.cause_name == "Non-payment")].iloc[0]
    tf25 = q4[(q4.year == 2025) & (q4.fault_group == "no-fault")]["share_pct"].sum()
    return {
        "statewide_rate_per_1000_renters_2024_25": statewide,
        "q1_top_town": q1.iloc[0][["town_name", "filing_rate_per_1000_renters"]].to_dict(),
        "q1_top5": q1.head(5)[["town_name", "filing_rate_per_1000_renters"]].to_dict("records"),
        "q1_top10_by_count_towns": top10["towns"],
        "q1_top10_share_of_filings_pct": float(top10["share_of_filings_pct"]),
        "q1_top10_share_of_renters_pct": float(top10["share_of_renter_households_pct"]),
        "q2_burden_quartile_rates": q2[["burden_quartile", "burden_from_pct", "burden_to_pct", "pooled_filings_per_1000_renters"]].to_dict("records"),
        "q2_income_quartile_rates": q2c[["income_quartile", "income_from", "income_to", "pooled_filings_per_1000_renters"]].to_dict("records"),
        "q2_correlations": q2b.to_dict("records"),
        "q3_statewide": json.loads(q3b.to_json(orient="records")),
        "q3_highest_county_2025": q3.iloc[0][["county_name", "filings_per_1000_renters_2025"]].to_dict(),
        "q3_lowest_county_2025": q3.iloc[-1][["county_name", "filings_per_1000_renters_2025"]].to_dict(),
        "q4_nonpayment_share_2021": float(np21["share_pct"]),
        "q4_nonpayment_share_2025": float(np25["share_pct"]),
        "q4_nonpayment_filings_2025": int(np25["filings"]),
        "q4_no_fault_share_2025": float(tf25),
        "q5_source_validation": {k: (float(v) if isinstance(v, (int, float, np.floating, np.integer)) else v) for k, v in q5.to_dict().items()},
        **outcome_findings(r),
    }


def outcome_findings(r: dict[str, pd.DataFrame]) -> dict:
    q7, q7b, q8, q8b = r["q7_case_outcomes"], r["q7b_outcomes_by_cause"], r["q8_legal_representation"], r["q8b_money_judgments"]
    q9, q9b, q10, q2b = r["q9_long_run_by_county"], r["q9b_towns_vs_baseline"], r["q10_rental_vacancy"], r["q2b_affordability_correlations"]
    share = lambda y, o: float(q7[(q7.year == y) & (q7.outcome_name == o)]["share_of_disposed_pct"].iloc[0])  # noqa: E731
    cause = lambda c, o: float(q7b[(q7b.cause_name == c) & (q7b.outcome_name == o)]["share_of_cause_pct"].iloc[0])  # noqa: E731
    rep = q8.set_index("year")
    jd = q8b.set_index("year")
    counties = q9[~q9["area"].str.startswith("Massachusetts")]
    state = q9[q9["area"].str.startswith("Massachusetts")].iloc[0]
    corr = dict(zip(q2b["affordability_measure"], q2b["pearson_r"]))
    return {
        "q7_outcome_shares_2018": {o: share(2018, o) for o in ["Mediated", "Dismissed", "Defaulted", "Heard"]},
        "q7_outcome_shares_2024": {o: share(2024, o) for o in ["Mediated", "Dismissed", "Defaulted", "Heard"]},
        "q7_default_share_range": [float(q7[q7.outcome_name == "Defaulted"]["share_of_disposed_pct"].min()),
                                   float(q7[q7.outcome_name == "Defaulted"]["share_of_disposed_pct"].max())],
        "q7b_mediated_share_2023_24": {c: cause(c, "Mediated") for c in ["Non-payment", "Cause", "No Fault", "Foreclosure"]},
        "q7b_dismissed_share_2023_24": {c: cause(c, "Dismissed") for c in ["Non-payment", "Cause", "No Fault", "Foreclosure"]},
        "q8_landlords_with_lawyer_pct": {"2018": float(rep.loc[2018, "landlords_with_lawyer_pct"]), "2024": float(rep.loc[2024, "landlords_with_lawyer_pct"])},
        "q8_tenants_with_lawyer_pct": {"2018": float(rep.loc[2018, "tenants_with_lawyer_pct"]), "2024": float(rep.loc[2024, "tenants_with_lawyer_pct"]),
                                       "max": float(rep["tenants_with_lawyer_pct"].max()), "max_year": int(rep["tenants_with_lawyer_pct"].idxmax())},
        "q8_corporate_landlord_pct": {"2018": float(rep.loc[2018, "corporate_landlord_pct"]), "2024": float(rep.loc[2024, "corporate_landlord_pct"])},
        "q8b_avg_nonpayment_judgment_usd": {"2018": int(jd.loc[2018, "avg_nonpayment_judgment_usd"]), "2024": int(jd.loc[2024, "avg_nonpayment_judgment_usd"])},
        "q8b_total_nonpayment_judgments_musd_2024": float(jd.loc[2024, "total_nonpayment_judgments_musd"]),
        "q8b_landlord_share_of_judgments_pct_2024": float(jd.loc[2024, "landlord_share_of_judgments_pct"]),
        "q9_statewide_located_filings": {"avg_2018_19": float(state["avg_filings_2018_19"]), "2020": float(state["filings_2020"]),
                                         "avg_2023_24": float(state["avg_filings_2023_24"]), "pct_change": float(state["pct_change_vs_2018_19"])},
        "q9_biggest_county_rise": counties.iloc[0][["area", "pct_change_vs_2018_19"]].to_dict(),
        "q9_biggest_county_fall": counties.iloc[-1][["area", "pct_change_vs_2018_19"]].to_dict(),
        "q9b_towns_compared": int(len(q9b)),
        "q9b_towns_above_baseline": int((q9b["pct_change_vs_2018_19"] > 0).sum()),
        "q9b_top3": q9b.head(3)[["town_name", "pct_change_vs_2018_19"]].to_dict("records"),
        "q9b_bottom3": q9b.tail(3)[["town_name", "pct_change_vs_2018_19"]].to_dict("records"),
        "q10_vacancy_quartile_rates": q10[["vacancy_quartile", "vacancy_from_pct", "vacancy_to_pct", "pooled_filings_per_1000_renters"]].to_dict("records"),
        "q10_corr_rental_vacancy": float(corr["Rental vacancy rate"]),
        "q10_corr_poverty": float(corr["Poverty rate"]),
        "q10_corr_b25071": float(corr["Median rent as % of household income (Census B25071)"]),
    }


def model_findings(r: dict[str, pd.DataFrame]) -> dict:
    """Q2d: fit the multivariable affordability model on the q2d input rows and save its tables."""
    m = affordability_model.run(r["q2d_model_data"])
    m["coefficients"].to_csv(OUT / "q2d_model_coefficients.csv", index=False)
    m["towns"].to_csv(OUT / "q2d_model_towns.csv", index=False)
    big = m["towns"][m["towns"]["renter_households"] >= 1000]
    cols = ["town_name", "filing_rate_per_1000_renters", "predicted_rate", "difference"]
    # robustness: refit without the town furthest above its prediction
    top = m["towns"].iloc[0]["town_name"]
    m2 = affordability_model.run(r["q2d_model_data"][r["q2d_model_data"]["town_name"] != top])
    coef2 = dict(zip(m2["coefficients"]["measure"], m2["coefficients"]["change_in_rate_per_sd"]))
    labels = affordability_model.MEASURES
    return {
        "q2d_towns_used": m["towns_used"],
        "q2d_r2": m["r2"],
        "q2d_cv_r2": m["cv_r2"],
        "q2d_cv_r2_income_only": m["cv_r2_income_only"],
        "q2d_cv_r2_without_housing_age": m["cv_r2_without_housing_age"],
        "q2d_coefficients": m["coefficients"][["measure", "one_sd", "change_in_rate_per_sd"]].to_dict("records"),
        "q2d_most_above_prediction": big.head(5)[cols].to_dict("records"),
        "q2d_most_below_prediction": big.tail(3)[cols].to_dict("records"),
        "q2d_robust_without_town": top,
        "q2d_robust_poverty_coef": float(coef2[labels["poverty_rate_pct"]]),
        "q2d_robust_housing_age_coef": float(coef2[labels[affordability_model.HOUSING_AGE]]),
    }


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)  # analysis never writes to the warehouse
    r = run_queries(con)
    charts(con, r)
    f = {**findings(con, r), **model_findings(r)}
    (OUT / "key_findings.json").write_text(json.dumps(f, indent=2, default=str), encoding="utf-8")
    con.close()
    print(json.dumps(f, indent=2, default=str))


if __name__ == "__main__":
    main()
