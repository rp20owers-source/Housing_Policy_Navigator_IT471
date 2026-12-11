"""Housing Policy Navigator: AI-Powered Housing Information and Data Analytics
IT471 project - Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan

Run:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "analysis"))
import affordability_model  # noqa: E402  (Q2d model, shared with analysis/run_analysis.py)
import assistant as nav_mod  # noqa: E402

WAREHOUSE = ROOT / "warehouse" / "housing_navigator.duckdb"
TEAM = "Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan"
BLUE, ORANGE = "#2a6fdb", "#e8833a"

st.set_page_config(page_title="Housing Policy Navigator", page_icon="🏠", layout="wide")


# ----------------------------------------------------------------------------- data access (read-only)
@st.cache_resource
def warehouse() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(WAREHOUSE), read_only=True)


@st.cache_data
def q(sql: str, params: tuple = ()) -> pd.DataFrame:
    return warehouse().cursor().execute(sql, list(params)).df()


def sql_file(name: str) -> pd.DataFrame:
    return q((ROOT / "sql" / "analysis" / f"{name}.sql").read_text(encoding="utf-8"))


@st.cache_data
def q2d_model() -> dict:
    """Q2d: the multivariable model, fitted once per session on the warehouse view."""
    return affordability_model.run(sql_file("q2d_model_data"))


def pretty(df: pd.DataFrame) -> pd.DataFrame:
    """Readable column headers for result tables (filings_per_1000_renters -> Filings per 1,000 renters)."""
    def label(c: str) -> str:
        s = (c.replace("_pct", " (%)").replace("_usd", " ($)").replace("per_1000", "per 1,000")
              .replace("_key", "").replace("_", " "))
        s = (s[:1].upper() + s[1:]).replace(" id", " ID").replace(" sd", " SD")
        return "URL" if s == "Url" else s
    return df.rename(columns=label)


if not WAREHOUSE.exists():
    st.error("Warehouse not found. Run `python run_pipeline.py` first.")
    st.stop()

profile = q("SELECT * FROM vw_town_profile")
state_rate = q("SELECT ROUND(1000.0 * SUM(avg_annual_filings_2024_25) / SUM(renter_households), 1) AS r FROM vw_town_profile")["r"][0]
recon = q("SELECT * FROM etl_reconciliation ORDER BY year_key")

# ----------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### 🏠 Housing Policy Navigator")
    st.caption(f"IT471 project · {TEAM}")
    st.divider()
    st.markdown("**AI assistant settings**")
    use_ai = st.toggle("Use Claude for answers", value=nav_mod.llm_available(),
                       help="Off = answers are assembled directly from the verified sources (no API needed).")
    api_key = st.text_input("Anthropic API key (optional)", type="password",
                            help="Kept only in this browser session's memory. Leave blank to use ANTHROPIC_API_KEY "
                                 "or an `ant auth login` profile on this computer.")
    model = st.text_input("Model", value=nav_mod.DEFAULT_MODEL)
    st.divider()
    st.markdown("**Data sources**")
    st.caption("Eviction filings: Massachusetts Trial Court summary-process records (MassCourts), compiled by "
               "MassLandlords (filings 2021-2025, case outcomes 2018-2024) · cross-check: Trial Court data for Greater Boston, "
               "Jan-Jun 2022 · Housing costs, income, poverty, vacancy & housing stock: U.S. Census "
               "ACS 2020-2024 5-year · Policy information: Mass.gov tenant guides, Massachusetts General Laws "
               "(malegislature.gov), City of Boston, HUD")
    st.caption("General information, not legal advice.")

st.title("Housing Policy Navigator")
st.markdown("**AI-powered housing information and data analytics for Massachusetts renters and the organizations that serve them.**")

tabs = st.tabs(["Overview", "Community explorer", "Affordability & evictions", "Trends & causes",
                "Court outcomes & long run", "Ask the Navigator", "Data quality & sources"])

# ----------------------------------------------------------------------------- Overview
with tabs[0]:
    latest = recon.iloc[-1]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Eviction cases filed, 2025", f"{int(latest.total_cases_reported):,}",
              f"{100 * (latest.total_cases_reported / recon.iloc[-2].total_cases_reported - 1):+.1f}% vs 2024", delta_color="inverse")
    c2.metric("Statewide filing rate", f"{state_rate}", "per 1,000 renter households / yr (2024-25)", delta_color="off",
              help="Counts filings whose location is given (94% of 2024-25 filings), the same basis as the town rates.")
    causes = sql_file("q4_filing_causes")
    np25 = causes[(causes.year == 2025) & (causes.cause_name == "Non-payment")]["share_pct"].iloc[0]
    c3.metric("Filings for non-payment, 2025", f"{np25:.0f}%")
    c4.metric("Towns in the warehouse", f"{len(profile)}", f"{int(latest.pct_allocated)}% of 2025 filings mapped to a town", delta_color="off")

    st.markdown("""
#### The problem
People facing eviction often cannot afford a lawyer and find housing law hard to understand. Housing agencies,
legal-aid groups and policymakers also need to know **where** evictions are concentrated and **why**, so they can
target limited prevention resources.

#### What this tool does
* **Data warehouse + BI dashboard** - a DuckDB star schema combines five years of eviction filings for every
  Massachusetts city and town with Census housing-cost and income data, to answer: *How do eviction filing patterns
  differ across Massachusetts communities, and how are they related to housing affordability?*
* **AI assistant** - a LangChain + Claude assistant explains Massachusetts eviction law in plain language, using only
  verified excerpts of official sources stored in the warehouse, and can pull local eviction statistics for a town.
""")
    st.markdown("#### Business questions answered")
    st.markdown("""
1. **Which communities have the highest eviction filing rates, and how concentrated are filings?** → *Community explorer*
2. **How are filing rates related to housing affordability (rent burden, renter income)?** → *Affordability & evictions*
3. **How have filings changed from 2021 to 2025, and which counties have the highest rates?** → *Trends & causes*
4. **Why are evictions filed (non-payment vs. fault vs. no-fault)?** → *Trends & causes*
""")

# ----------------------------------------------------------------------------- Community explorer (Q1)
with tabs[1]:
    st.subheader("Q1. Which communities have the highest eviction filing rates?")
    f1, f2 = st.columns([2, 1])
    counties = sorted(profile["county_name"].unique())
    pick = f1.multiselect("Counties", counties, default=counties)
    min_r = f2.slider("Minimum renter households", 0, 5000, 1000, 250,
                      help="Small towns can show extreme rates from a handful of cases.")
    view = profile[profile["county_name"].isin(pick) & (profile["renter_households"] >= min_r)].copy()
    top = view.nlargest(20, "filing_rate_per_1000_renters").sort_values("filing_rate_per_1000_renters")
    fig = px.bar(top, x="filing_rate_per_1000_renters", y="town_name", orientation="h", color="county_name",
                 hover_data={"renter_households": ":,", "avg_annual_filings_2024_25": ":.0f", "rent_burden_30plus_pct": True},
                 labels={"filing_rate_per_1000_renters": "Filings per 1,000 renter households (2024-25 avg)",
                         "town_name": "", "county_name": "County"})
    fig.add_vline(x=state_rate, line_dash="dash", line_color="gray", annotation_text=f"Statewide {state_rate}",
                  annotation_position="top", annotation_yshift=4)
    fig.update_yaxes(categoryorder="total ascending")
    fig.update_layout(height=560, margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(fig, width="stretch")

    conc = sql_file("q1b_filing_concentration")
    t10 = conc[conc.town_group.str.startswith("Top")].iloc[0]
    st.info(f"**Concentration:** the 10 towns with the most filings ({t10.towns}) account for "
            f"**{t10.share_of_filings_pct}%** of allocated filings but **{t10.share_of_renter_households_pct}%** of the state's renter households.")

    st.markdown("##### Look up a town")
    town = st.selectbox("Town", sorted(profile["town_name"]), index=sorted(profile["town_name"]).index("Boston"))
    trow = profile[profile.town_name == town].iloc[0]
    hist = q("SELECT year, filings, filings_per_1000_renters FROM vw_town_year_rates WHERE town_name = ? ORDER BY year", (town,))
    a, b, c, d = st.columns(4)
    a.metric("Filing rate (2024-25)", f"{trow.filing_rate_per_1000_renters}", f"{trow.filing_rate_per_1000_renters - state_rate:+.1f} vs state", delta_color="inverse")
    b.metric("Renter households", f"{int(trow.renter_households):,}")
    c.metric("Renters cost-burdened", f"{trow.rent_burden_30plus_pct}%")
    d.metric("Median renter income", f"${trow.median_renter_income:,.0f}" if pd.notna(trow.median_renter_income) else "n/a",
             help="n/a = the Census does not publish this estimate for the town: too few sample households, or a margin of "
                  "error larger than the median itself.")
    if pd.notna(trow.renter_units_built_1980_later_pct):
        st.caption(f"Rental housing in {town} (ACS): {trow.renter_units_single_family_pct:.0f}% of renter homes are "
                   f"single-family, {trow.renter_units_2to4_pct:.0f}% in 2-4 unit buildings, "
                   f"{trow.renter_units_20plus_pct:.0f}% in buildings with 20+ units; "
                   f"{trow.renter_units_built_1980_later_pct:.0f}% were built in 1980 or later.")
    fit_row = q2d_model()["towns"].query("town_name == @town")
    if not fit_row.empty:
        gap = fit_row.iloc[0]["difference"]
        st.caption(f"Affordability model (Q2d): given its affordability measures and housing age, {town} would be "
                   f"expected to file about {fit_row.iloc[0]['predicted_rate']} per 1,000 renter households; it files "
                   f"{abs(gap):.1f} {'more' if gap >= 0 else 'fewer'} than that. Large gaps point to local factors the "
                   "Census does not measure.")
    if trow.renter_households < nav_mod.SMALL_TOWN_RENTERS:
        st.caption(f"Caution: {town} has fewer than {nav_mod.SMALL_TOWN_RENTERS} renter households, so its rate rests on "
                   "very few cases and can change a lot from year to year.")
    if hist.empty:
        st.caption(f"No eviction filings with a location in {town} were recorded in 2021-2025.")
    else:  # years with no located filings have no row in the view: show them as 0
        hist = hist.set_index("year").reindex(range(2021, 2026), fill_value=0).rename_axis("year").reset_index()
        st.plotly_chart(px.bar(hist, x="year", y="filings", text="filings", title=f"{town}: eviction cases filed per year",
                               color_discrete_sequence=[BLUE], labels={"year": "Year", "filings": "Cases filed"})
                        .update_traces(texttemplate="%{text:,}")
                        .update_xaxes(type="category").update_yaxes(dtick=1 if hist.filings.max() < 10 else None)
                        .update_layout(height=320), width="stretch")

# ----------------------------------------------------------------------------- Affordability (Q2)
with tabs[2]:
    st.subheader("Q2. How are eviction filing rates related to housing affordability?")
    measure = st.radio("Affordability measure", ["rent_burden_30plus_pct", "rent_burden_50plus_pct", "median_renter_income", "median_gross_rent"],
                       horizontal=True, format_func=lambda m: {"rent_burden_30plus_pct": "% renters cost-burdened (30%+)",
                                                               "rent_burden_50plus_pct": "% severely burdened (50%+)",
                                                               "median_renter_income": "Median renter income",
                                                               "median_gross_rent": "Median gross rent"}[m])
    sc = profile[(profile.renter_households >= 500) & profile[measure].notna()]
    r = np.corrcoef(sc[measure], sc["filing_rate_per_1000_renters"])[0, 1]
    m_, b_ = np.polyfit(sc[measure], sc["filing_rate_per_1000_renters"], 1)
    fig = px.scatter(sc, x=measure, y="filing_rate_per_1000_renters", size="renter_households", hover_name="town_name",
                     color="county_name", size_max=40, opacity=0.65,
                     labels={"filing_rate_per_1000_renters": "Filings per 1,000 renter households", "county_name": "County"})
    xs = np.linspace(sc[measure].min(), sc[measure].max(), 50)
    fig.add_trace(go.Scatter(x=xs, y=m_ * xs + b_, mode="lines", name="Linear trend", line=dict(color=ORANGE, width=3)))
    fig.update_layout(height=520, margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(fig, width="stretch")
    st.caption(f"Pearson r = {r:.2f} across {len(sc)} towns with 500+ renter households. Correlation is not causation; "
               "town averages can hide differences between neighborhoods and households.")
    col1, col2 = st.columns(2)
    qb = sql_file("q2_affordability_relationship")
    qb["group"] = [f"Q{int(x.burden_quartile)}: {x.burden_from_pct:.0f}-{x.burden_to_pct:.0f}%" for x in qb.itertuples()]
    col1.plotly_chart(px.bar(qb, x="group", y="pooled_filings_per_1000_renters", text="pooled_filings_per_1000_renters",
                             title="Filing rate by rent-burden quartile", color_discrete_sequence=[BLUE],
                             labels={"group": "Share of renters cost-burdened", "pooled_filings_per_1000_renters": "Filings per 1,000 renters"}),
                      width="stretch")
    qi = sql_file("q2c_income_quartiles")
    qi["group"] = [f"Q{int(x.income_quartile)}: ${x.income_from/1000:.0f}k-{x.income_to/1000:.0f}k" for x in qi.itertuples()]
    col2.plotly_chart(px.bar(qi, x="group", y="pooled_filings_per_1000_renters", text="pooled_filings_per_1000_renters",
                             title="Filing rate by median renter income quartile", color_discrete_sequence=[ORANGE],
                             labels={"group": "Median renter household income", "pooled_filings_per_1000_renters": "Filings per 1,000 renters"}),
                      width="stretch")
    st.dataframe(pretty(sql_file("q2b_affordability_correlations")), hide_index=True, width="stretch")

    st.markdown("**All measures together (Q2d).** A linear model of each town's filing rate on five affordability "
                "measures and the age of the rental housing (share of renter homes built 1980 or later), six "
                "measures at once, fitted in Python on the warehouse view.")
    mdl = q2d_model()
    m1, m2, m3 = st.columns(3)
    m1.metric("Variation explained (R²)", f"{mdl['r2']:.0%}", help="Share of the difference between towns' filing rates "
              "that the six measures explain together, on the towns used to fit the model.")
    m2.metric("Out of sample (5-fold)", f"{mdl['cv_r2']:.1%}", help="The same, when each town is predicted by a model "
              "fitted without it. Renter income alone: " f"{mdl['cv_r2_income_only']:.1%}; without housing age: "
              f"{mdl['cv_r2_without_housing_age']:.1%}.")
    m3.metric("Towns in the model", mdl["towns_used"])
    c1, c2 = st.columns(2)
    coef = mdl["coefficients"]
    c1.dataframe(pd.DataFrame({
        "Measure": coef["measure"],
        "One SD": [f"${v:,.0f}" if m.startswith("Median renter") else f"{v:.1f} pts" for m, v in zip(coef["measure"], coef["one_sd"])],
        "Effect per SD": coef["change_in_rate_per_sd"].map("{:+.1f}".format),
    }), hide_index=True, width="stretch")
    c1.caption("Effect per SD = difference in filings per 1,000 renter households for a one-standard-deviation "
               "difference in the measure, holding the other measures constant (pts = percentage points). Descriptive, not causal.")
    big = mdl["towns"][mdl["towns"]["renter_households"] >= 1000]
    shown = pd.concat([big.head(6), big.tail(3)])
    c2.dataframe(pd.DataFrame({"Town": shown["town_name"],
                               "Actual rate": shown["filing_rate_per_1000_renters"].map("{:.1f}".format),
                               "Predicted": shown["predicted_rate"].map("{:.1f}".format),
                               "Difference": shown["difference"].map("{:+.1f}".format)}),
                 hide_index=True, width="stretch", height=35 * (len(shown) + 1) + 2)
    c2.caption("Towns with 1,000+ renter households filing most above (top) and below (bottom) what their affordability "
               "predicts (filings per 1,000 renter households): local factors the Census measures do not capture.")

# ----------------------------------------------------------------------------- Trends & causes (Q3, Q4)
with tabs[3]:
    st.subheader("Q3. How have eviction filings changed, and where are rates highest?")
    t = sql_file("q3b_statewide_trend")
    col1, col2 = st.columns(2)
    col1.plotly_chart(px.line(t, x="year", y="statewide_filings", markers=True, text="statewide_filings",
                              title="Statewide eviction cases filed", labels={"year": "Year", "statewide_filings": "Cases filed"})
                      .update_traces(textposition="top center", texttemplate="%{text:,}")
                      .update_layout(yaxis_rangemode="tozero").update_xaxes(dtick=1), width="stretch")
    cty = sql_file("q3_trend_by_county").sort_values("filings_per_1000_renters_2025")
    col2.plotly_chart(px.bar(cty, x="filings_per_1000_renters_2025", y="county_name", orientation="h",
                             text="filings_per_1000_renters_2025", title="2025 filing rate by county",
                             color_discrete_sequence=[BLUE],
                             labels={"filings_per_1000_renters_2025": "Filings per 1,000 renter households", "county_name": ""}),
                      width="stretch")
    st.caption("Statewide totals are complete. County and town counts include only filings whose location is given "
               "(75% in 2021, 80-81% in 2022-23, 92% in 2024, 95% in 2025), and the missing locations are not spread evenly, "
               "so county change is shown for 2024-2025 only and earlier county counts are lower bounds.")
    st.dataframe(pretty(sql_file("q3_trend_by_county")), hide_index=True, width="stretch")
    st.subheader("Q4. Why are evictions filed?")
    cz = sql_file("q4_filing_causes")
    st.plotly_chart(px.bar(cz, x="year", y="share_pct", color="cause_name", text="share_pct",
                           title="Share of statewide filings by initiating cause (%)",
                           category_orders={"cause_name": ["Non-payment", "Cause", "No Fault", "Foreclosure", "Unknown/Other"]},
                           labels={"share_pct": "% of filings", "cause_name": "Cause", "year": "Year"}).update_traces(texttemplate="%{text:.0f}")
                    .update_xaxes(dtick=1),
                    width="stretch")
    st.info("Most filings are for **non-payment of rent**, and that share grew from 2021 to 2025. This is why the assistant "
            "explains rental assistance (RAFT) and the court's duty under M.G.L. c.239 s.15 to pause a case brought only for "
            "unpaid rent while the tenant's application for publicly funded rental assistance is pending.")

# ----------------------------------------------------------------------------- Outcomes & long run
with tabs[4]:
    st.subheader("Q9. Are eviction filings back to their pre-pandemic level, and where?")
    st.caption("From the annual outcome reports, which re-read each year's cases about 18 months later (2018-2024). "
               "Both periods come from the same source, so they were counted the same way. Counts include only filings "
               "that name a city or town.")
    lr = sql_file("q9_long_run_by_county")
    state_row = lr[lr["area"].str.startswith("Massachusetts")].iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Located filings a year, 2018-19 average", f"{state_row.avg_filings_2018_19:,.0f}")
    c2.metric("Filings in 2020 (moratorium year)", f"{state_row.filings_2020:,.0f}")
    c3.metric("Located filings a year, 2023-24 average", f"{state_row.avg_filings_2023_24:,.0f}", f"{state_row.pct_change_vs_2018_19:+.1f}% vs 2018-19")
    cl = lr[~lr["area"].str.startswith("Massachusetts")].sort_values("pct_change_vs_2018_19")
    st.plotly_chart(px.bar(cl, x="pct_change_vs_2018_19", y="area", orientation="h", text="pct_change_vs_2018_19",
                           title="Change in yearly filings by county: 2023-24 vs 2018-19 (%)", color_discrete_sequence=[BLUE],
                           labels={"pct_change_vs_2018_19": "% change", "area": ""}).update_traces(texttemplate="%{text:+.0f}%"),
                    width="stretch")
    st.dataframe(pretty(sql_file("q9b_towns_vs_baseline")), hide_index=True, width="stretch")

    st.subheader("Q7. How do eviction cases end?")
    oc = sql_file("q7_case_outcomes")
    st.plotly_chart(px.bar(oc, x="year", y="share_of_disposed_pct", color="outcome_name", text="share_of_disposed_pct",
                           title="Share of disposed cases by outcome, by year filed (%)",
                           category_orders={"outcome_name": ["Mediated", "Dismissed", "Defaulted", "Heard", "Other"]},
                           labels={"share_of_disposed_pct": "% of disposed cases", "outcome_name": "Outcome", "year": "Year filed"})
                    .update_traces(texttemplate="%{text:.0f}").update_xaxes(dtick=1), width="stretch")
    st.dataframe(pretty(q("SELECT outcome_name, court_record_terms, tenant_meaning FROM dim_case_outcome ORDER BY outcome_key")),
                 hide_index=True, width="stretch")
    st.dataframe(pretty(sql_file("q7b_outcomes_by_cause")), hide_index=True, width="stretch")

    st.subheader("Q8. Who has a lawyer, and how large are money judgments?")
    rp = sql_file("q8_legal_representation")
    c1, c2 = st.columns(2)
    c1.plotly_chart(px.line(rp.rename(columns={"landlords_with_lawyer_pct": "Landlords with a lawyer", "tenants_with_lawyer_pct": "Tenants with a lawyer"})
                            .melt(id_vars="year", value_vars=["Landlords with a lawyer", "Tenants with a lawyer"]),
                            x="year", y="value", color="variable", markers=True, title="Cases with a lawyer (%)",
                            color_discrete_sequence=[BLUE, ORANGE],
                            labels={"value": "% of cases", "year": "Year filed", "variable": ""})
                    .update_layout(yaxis_rangemode="tozero").update_xaxes(dtick=1), width="stretch")
    jd = sql_file("q8b_money_judgments")
    c2.plotly_chart(px.bar(jd, x="year", y="avg_nonpayment_judgment_usd", text="avg_nonpayment_judgment_usd",
                           title="Average non-payment money judgment ($, not inflation-adjusted)", color_discrete_sequence=[BLUE],
                           labels={"avg_nonpayment_judgment_usd": "Dollars", "year": "Year filed"})
                    .update_traces(texttemplate="$%{text:,}").update_xaxes(dtick=1), width="stretch")
    st.info("Tenants rarely have a lawyer while most landlords do. Free legal help is listed in the assistant's "
            "\"where to get help\" answers.")

    st.subheader("Q10. Do tighter rental markets have higher filing rates?")
    st.dataframe(pretty(sql_file("q10_rental_vacancy")), hide_index=True, width="stretch")
    st.caption("Towns with 500+ renter households, grouped by rental vacancy rate (ACS 2020-2024). The pooled filing rate "
               "is about the same in every group, so vacancy alone does not explain where filings are high.")

# ----------------------------------------------------------------------------- Assistant
with tabs[5]:
    st.subheader("Ask the Navigator")
    st.caption("Plain-language answers about Massachusetts eviction and tenant law, grounded in verified official sources. "
               "Mention a city or town to include its eviction statistics. Do not enter names, addresses or case numbers.")
    st.caption("Covers notices to quit, the eviction court process, tenant defenses, rental assistance (RAFT), retaliation, "
               "lockouts and utility shut-offs, security deposits, and repairs, shelter and housing help in Boston.")
    if "chat" not in st.session_state:
        st.session_state.chat = []
    examples = ["I got a 14-day notice to quit for unpaid rent. What does it mean?",
                "I applied for RAFT. Can my landlord still get an eviction judgment?",
                "My landlord changed the locks. Is that allowed?",
                "How common are evictions in Springfield?"]
    ex_cols = st.columns(len(examples))
    clicked = None
    for col, ex in zip(ex_cols, examples):
        if col.button(ex, width="stretch"):
            clicked = ex
    for turn in st.session_state.chat:
        with st.chat_message(turn["role"]):
            st.markdown(turn["content"])
    question = st.chat_input("Ask a question about Massachusetts eviction or tenant law") or clicked
    if question:
        st.session_state.chat.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        llm = None
        if use_ai and not nav_mod.llm_available(api_key or None):
            st.info(nav_mod.NO_CREDENTIALS + " Using verified-source answers for now.")
        elif use_ai:
            try:
                llm = nav_mod.make_llm(model.strip() or nav_mod.DEFAULT_MODEL, api_key or None)
            except Exception as exc:  # e.g. langchain-anthropic not installed
                st.warning(f"Claude could not be started ({type(exc).__name__}); using verified-source answers.")
        navigator = nav_mod.Navigator(warehouse().cursor(), llm)
        with st.chat_message("assistant"):
            with st.spinner("Checking the official sources..."):
                ans = navigator.ask(question)
            if ans.note:
                st.warning(ans.note)
            st.markdown(ans.text)
            if ans.sources:
                with st.expander(f"Sources ({len(ans.sources)}) · mode: {'Claude via LangChain' if ans.mode == 'llm' else 'verified sources only'}"):
                    for s in ans.sources:
                        st.markdown(f"**[{s['section_id']}] {s['title']}** - {s['publisher']}, {s['section_locator']} "
                                    f"({s['jurisdiction']})  \n> \"{s['excerpt']}\"  \n[{s['url']}]({s['url']})")
        st.session_state.chat.append({"role": "assistant", "content": ans.text})
        try:
            nav_mod.log_question(ans)
        except Exception:  # the usage log is optional and must never stop an answer from showing
            pass
    log = nav_mod.read_log()
    if log is not None and not log.empty:
        with st.expander("Assistant usage (BI on questions asked - no question text is stored)"):
            st.dataframe(log.groupby(["topic_name", "outcome", "answer_mode"], dropna=False).size().reset_index(name="questions"),
                         hide_index=True, width="stretch")

# ----------------------------------------------------------------------------- Data quality
with tabs[6]:
    st.subheader("Data pipeline, quality checks and sources")
    st.image(str(ROOT / "docs" / "figures" / "architecture.png"), caption="Data pipeline: extract -> transform -> DuckDB star schema -> SQL / BI / AI")
    st.markdown("##### Reconciliation: every filing on the source page is either assigned to a town or kept as 'unallocated'")
    st.dataframe(pretty(recon), hide_index=True, width="stretch")
    st.dataframe(pretty(sql_file("q6_unallocated_quality")), hide_index=True, width="stretch")
    st.markdown("##### Same check for the annual outcome reports (2018-2024)")
    st.dataframe(pretty(q("SELECT * FROM etl_reconciliation_outcome_reports ORDER BY year_key")), hide_index=True, width="stretch")
    v = sql_file("q5_source_validation").iloc[0]
    st.success(f"**Independent cross-check:** for {int(v.towns_compared)} Greater Boston towns, town-level counts in this warehouse "
               f"(full-year 2022) and a published Greater Boston dataset credited to the Trial Court (Jan-Jun 2022, towns interpolated "
               f"from ZIP codes) have a correlation of **r = {v.pearson_r_town_counts}**.")
    st.markdown("##### Policy knowledge base (every excerpt verified verbatim against the saved official page)")
    st.dataframe(pretty(q("SELECT section_id, title, publisher, section_locator, url, review_status FROM policy_section ORDER BY section_id")),
                 hide_index=True, width="stretch")
    st.markdown("##### Knowledge-base coverage by topic and jurisdiction")
    st.dataframe(pretty(sql_file("q11_knowledge_base_coverage")), hide_index=True, width="stretch")
    st.caption("Massachusetts sections apply in Boston too; Boston rows count Boston-only resources. Where a topic has no "
               "verified section, the assistant says it has no source instead of guessing.")
    manifest =json.loads((ROOT / "data" / "raw" / "extract_manifest.json").read_text(encoding="utf-8"))
    st.markdown("##### Raw source files")
    st.dataframe(pd.DataFrame(manifest)[["file", "url", "retrieved_at", "bytes"]], hide_index=True, width="stretch")
