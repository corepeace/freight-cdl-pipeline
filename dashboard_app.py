"""
Interactive Executive Command Center — U.S. Distribution Center Siting &
Freight–Labor Gap Analysis (2018–2023).

Connects live to Azure / Aiven MySQL via Question/db_conn.py (SQLAlchemy + TLS),
caches the relational tables in memory, and provides real-time "What-If" sliders
for market scale cutoffs (Top N), study window, industry scope, commodity mix,
and 10-year DC lease economics.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent
QUESTION_DIR = ROOT / "Question"
if str(QUESTION_DIR) not in sys.path:
    sys.path.insert(0, str(QUESTION_DIR))

from db_conn import get_engine  # noqa: E402

# ---------------------------------------------------------------------------
# PAGE CONFIG & MINIMAL EXECUTIVE STYLING
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Freight–Labor Gap | DC Siting Command Center",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.4rem; padding-bottom: 2rem; }
    div[data-testid="stMetric"] {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 12px 16px;
    }
    .tier-pill {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 0.8rem;
        font-weight: 600;
        margin-right: 6px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Unified executive palette across all visuals
GREEN = "#1B7837"   # Shortlist / Selective Entry
RED = "#C0392B"     # Oversupplied / Avoid Long-Term
BLUE = "#2563EB"    # Small / Specialized Above-Parity Hubs
GRAY = "#CBD5E1"    # Other Metros
SLATE = "#475569"   # Loose Labor / Neutral

CPI_2018 = 251.107
CPI_2023 = 304.702

COLD_CHAIN = {"01", "03", "05", "07"}
SECURE_HIGH_VALUE = {"08", "09", "21", "35", "38"}
BULK_NON_WAREHOUSE = {
    "02", "04", "10", "11", "12", "13", "14", "15", "16", "17",
    "18", "19", "22", "25", "31", "41",
}


# ---------------------------------------------------------------------------
# 1. LIVE DATABASE EXTRACTION (CACHED FOR INSTANT SLIDER INTERACTIVITY)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner="Connecting live to MySQL and loading 2018–2023 tables...")
def load_live_tables():
    engine = get_engine()
    with engine.connect() as conn:
        faf = pd.read_sql(
            text(
                "SELECT dms_dest, sctg2, year, tons_thousand, value_million "
                "FROM fact_faf WHERE is_preliminary = 0"
            ),
            conn,
        )
        qcew = pd.read_sql(
            text(
                "SELECT area_fips, own_code, industry_code, year, "
                "annual_avg_estabs, annual_avg_emplvl, total_annual_wages "
                "FROM fact_qcew WHERE own_code = 5 AND industry_code IN ('484', '493')"
            ),
            conn,
        )
        crosswalk = pd.read_sql(
            text("SELECT area_fips, faf_region_id FROM xwalk_region_county"),
            conn,
        )
        regions = pd.read_sql(
            text("SELECT faf_region_id, faf_region_name_short, faf_region_name FROM dim_faf_region"),
            conn,
        )
        sctg = pd.read_sql(
            text("SELECT sctg2, commodity_title FROM dim_sctg"),
            conn,
        )
    engine.dispose()

    faf["faf_zone"] = faf["dms_dest"].astype(str).str.zfill(3)
    faf["sctg2"] = faf["sctg2"].astype(str).str.zfill(2)

    qcew["area_fips"] = qcew["area_fips"].astype(str).str.zfill(5)
    qcew["industry_code"] = pd.to_numeric(qcew["industry_code"]).astype(int).astype(str)
    qcew = qcew[
        qcew["own_code"].eq(5)
        & qcew["industry_code"].isin(["484", "493"])
        & ~qcew["area_fips"].str.endswith("999")
        & ~qcew["area_fips"].str[:2].isin(["72", "78"])
    ].copy()

    crosswalk["area_fips"] = crosswalk["area_fips"].astype(str).str.zfill(5)
    crosswalk["faf_zone"] = crosswalk["faf_region_id"].astype(str).str.zfill(3)

    regions["faf_zone"] = regions["faf_region_id"].astype(str).str.zfill(3)
    for col in ("faf_region_name_short", "faf_region_name"):
        regions[col] = (
            regions[col]
            .astype(str)
            .str.replace("_x000D_", "", regex=False)
            .str.strip()
        )
    regions["is_metro"] = regions["faf_region_name"].str.contains(
        "CFS Area", case=False, na=False
    )

    sctg["sctg2"] = sctg["sctg2"].astype(str).str.zfill(2)
    sctg["commodity_title"] = (
        sctg["commodity_title"].astype(str).str.replace("_x000D_", "", regex=False).str.strip()
    )
    sctg["storage_class"] = np.select(
        [
            sctg["sctg2"].isin(COLD_CHAIN),
            sctg["sctg2"].isin(SECURE_HIGH_VALUE),
            sctg["sctg2"].isin(BULK_NON_WAREHOUSE),
        ],
        ["Cold-chain", "Secure / high-value", "Bulk (non-warehouse)"],
        default="General dry",
    )
    return faf, qcew, crosswalk, regions, sctg


# ---------------------------------------------------------------------------
# 2. DYNAMIC PANEL ENGINE (REACTS TO EVERY SLIDER IN REAL TIME)
# ---------------------------------------------------------------------------
def build_what_if_metrics(
    faf: pd.DataFrame,
    qcew: pd.DataFrame,
    crosswalk: pd.DataFrame,
    regions: pd.DataFrame,
    start_yr: int,
    end_yr: int,
    industries: list[str],
    min_cov: float,
    top_n: int,
    shortlist_k: int,
):
    years_window = list(range(start_yr, end_yr + 1))

    freight = (
        faf[faf["year"].between(start_yr, end_yr)]
        .groupby(["faf_zone", "year"], as_index=False)["tons_thousand"]
        .sum()
        .rename(columns={"tons_thousand": "tons_k"})
    )

    q_sub = qcew[qcew["industry_code"].isin(industries)].copy()

    def _interp(val_col):
        wide = q_sub.pivot_table(
            index=["area_fips", "industry_code"],
            columns="year",
            values=val_col,
            aggfunc="first",
        ).reindex(columns=years_window)
        return wide.interpolate(axis=1, limit=2, limit_area="inside"), wide

    emp_filled, emp_raw = _interp("annual_avg_emplvl")
    wage_filled, _ = _interp("total_annual_wages")

    max_gaps = min(2, max(0, len(years_window) - 2))
    balanced = (
        emp_raw[start_yr].notna()
        & emp_raw[end_yr].notna()
        & (emp_raw.isna().sum(axis=1) <= max_gaps)
    )

    county = pd.concat(
        [
            emp_filled.loc[balanced].stack().rename("emp_total"),
            wage_filled.reindex(emp_filled.index).loc[balanced].stack().rename("total_wages"),
        ],
        axis=1,
    ).reset_index()

    county = county.merge(
        crosswalk[["area_fips", "faf_zone"]],
        on="area_fips",
        how="left",
        validate="many_to_one",
    )
    labor = county.groupby(["faf_zone", "year"], as_index=False)[
        ["emp_total", "total_wages"]
    ].sum()

    # Coverage audit at end_yr
    estabs_end = q_sub[q_sub["year"] == end_yr].merge(
        crosswalk[["area_fips", "faf_zone"]], on="area_fips"
    )
    estabs_end["kept"] = (
        estabs_end.set_index(["area_fips", "industry_code"]).index.isin(
            balanced[balanced].index
        )
    )
    coverage = (
        estabs_end[estabs_end["kept"]].groupby("faf_zone")["annual_avg_estabs"].sum()
        / estabs_end.groupby("faf_zone")["annual_avg_estabs"].sum()
        * 100
    )

    panel = freight.merge(labor, on=["faf_zone", "year"], how="left")
    panel["avg_annual_pay"] = panel["total_wages"] / panel["emp_total"]
    panel["tons_per_worker"] = panel["tons_k"] * 1000 / panel["emp_total"]

    # National benchmark across the chosen window & industry filter
    us = panel.groupby("year")[["tons_k", "emp_total", "total_wages"]].sum()
    us_tons_pct = (us.loc[end_yr, "tons_k"] / us.loc[start_yr, "tons_k"] - 1) * 100
    us_emp_pct = (us.loc[end_yr, "emp_total"] / us.loc[start_yr, "emp_total"] - 1) * 100
    us_gap = us_tons_pct - us_emp_pct
    us_tpw_chg = (
        (us.loc[end_yr, "tons_k"] / us.loc[end_yr, "emp_total"])
        / (us.loc[start_yr, "tons_k"] / us.loc[start_yr, "emp_total"])
        - 1
    ) * 100

    use_cpi = (start_yr == 2018) and (end_yr == 2023)
    cpi_ratio = (CPI_2023 / CPI_2018) if use_cpi else 1.0
    us_pay_chg = (
        (us.loc[end_yr, "total_wages"] / us.loc[end_yr, "emp_total"])
        / ((us.loc[start_yr, "total_wages"] / us.loc[start_yr, "emp_total"]) * cpi_ratio)
        - 1
    ) * 100

    start_df = panel[panel["year"] == start_yr].set_index("faf_zone")
    end_df = panel[panel["year"] == end_yr].set_index("faf_zone")

    reg_idx = regions.set_index("faf_zone")
    gap = pd.DataFrame(index=end_df.index)
    gap["faf_name"] = gap.index.map(reg_idx["faf_region_name_short"])
    gap["faf_full"] = gap.index.map(reg_idx["faf_region_name"])
    gap["is_metro"] = reg_idx["is_metro"].reindex(gap.index).fillna(False).astype(bool)
    gap["tons_k_start"] = start_df["tons_k"]
    gap["tons_k_end"] = end_df["tons_k"]
    gap["emp_start"] = start_df["emp_total"]
    gap["emp_end"] = end_df["emp_total"]
    gap["tons_growth_pct"] = (end_df["tons_k"] / start_df["tons_k"] - 1) * 100
    gap["emp_growth_pct"] = (end_df["emp_total"] / start_df["emp_total"] - 1) * 100
    gap["gap_index"] = gap["tons_growth_pct"] - gap["emp_growth_pct"]
    gap["tons_per_worker_start"] = start_df["tons_per_worker"]
    gap["tons_per_worker_end"] = end_df["tons_per_worker"]
    gap["tons_per_worker_chg_pct"] = (
        end_df["tons_per_worker"] / start_df["tons_per_worker"] - 1
    ) * 100
    gap["pay_growth_pct"] = (
        end_df["avg_annual_pay"] / (start_df["avg_annual_pay"] * cpi_ratio) - 1
    ) * 100
    gap["coverage_pct"] = coverage.reindex(gap.index).fillna(0.0)

    metros = gap[gap["is_metro"] & (gap["coverage_pct"] >= min_cov)].copy()
    metros = metros.dropna(subset=["tons_growth_pct", "emp_growth_pct"])
    metros["tonnage_rank"] = metros["tons_k_end"].rank(ascending=False, method="first").astype(int)
    metros["is_top_n"] = metros["tonnage_rank"] <= top_n

    top_n_df = metros[metros["is_top_n"]].sort_values("gap_index", ascending=False).copy()
    shortlist_names = set(top_n_df.head(shortlist_k)["faf_name"])
    metros["is_shortlist"] = metros["faf_name"].isin(shortlist_names)
    top_n_df["is_shortlist"] = top_n_df["faf_name"].isin(shortlist_names)

    def _classify(r):
        if r["is_shortlist"]:
            return f"Top-{shortlist_k} Shortlist (Tightest)"
        if r["is_top_n"]:
            if r["gap_index"] >= us_gap:
                return "Top-N Selective (Above U.S. Gap)"
            return "Top-N Oversupplied (Avoid Long-Term)"
        if r["gap_index"] > 0:
            return "Small / Specialized Above Parity"
        return "Other U.S. Metros"

    metros["tier"] = metros.apply(_classify, axis=1)
    top_n_df["tier"] = top_n_df.apply(_classify, axis=1)

    total_metro_tons = metros["tons_k_end"].sum()
    top_n_share = (top_n_df["tons_k_end"].sum() / total_metro_tons * 100) if total_metro_tons else 0.0

    # Carrier splintering (NAICS 484 national series)
    q484 = qcew[qcew["industry_code"] == "484"].dropna(
        subset=["annual_avg_estabs", "annual_avg_emplvl"]
    )
    c484 = q484.groupby("year")[["annual_avg_estabs", "annual_avg_emplvl"]].sum().sort_index()
    c484["avg_size"] = c484["annual_avg_emplvl"] / c484["annual_avg_estabs"]
    c484["estabs_idx"] = c484["annual_avg_estabs"] / c484.loc[start_yr, "annual_avg_estabs"] * 100
    c484["jobs_idx"] = c484["annual_avg_emplvl"] / c484.loc[start_yr, "annual_avg_emplvl"] * 100

    # Payroll leverage (tons per wage dollar at end_yr)
    pay_lev = gap[["faf_name", "is_metro", "tons_k_end"]].join(
        end_df[["total_wages"]], how="inner"
    )
    pay_lev = pay_lev[pay_lev["total_wages"] > 0].copy()
    pay_lev["tons_per_wage_dollar"] = (pay_lev["tons_k_end"] * 1000) / pay_lev["total_wages"]

    us_stats = {
        "us_tons_pct": us_tons_pct,
        "us_emp_pct": us_emp_pct,
        "us_gap": us_gap,
        "us_tpw_chg": us_tpw_chg,
        "us_pay_chg": us_pay_chg,
        "use_cpi": use_cpi,
        "top_n_share": top_n_share,
        "metro_count": len(metros),
    }
    return metros.reset_index(), top_n_df.reset_index(), us_stats, c484, pay_lev.reset_index()


# ---------------------------------------------------------------------------
# 3. LOAD DATA & SIDEBAR WHAT-IF CONTROLS
# ---------------------------------------------------------------------------
try:
    faf_df, qcew_df, xwalk_df, regions_df, sctg_df = load_live_tables()
except Exception as exc:
    st.error(f"Could not connect to live MySQL database: {exc}")
    st.info("Ensure CrossWalk/db_config.env (or DATABASE_URL) is configured and reachable.")
    st.stop()

st.sidebar.header("🎛️ What-If Screening Controls")

yr_start, yr_end = st.sidebar.select_slider(
    "Study Period (Years)",
    options=[2018, 2019, 2020, 2021, 2022, 2023],
    value=(2018, 2023),
)
if yr_start >= yr_end:
    st.sidebar.warning("Start year must be earlier than end year; adjusting end year.")
    yr_end = min(2023, yr_start + 1)

industry_choice = st.sidebar.selectbox(
    "Labor Scope (BLS QCEW)",
    [
        "Trucking + Warehousing (484 + 493)",
        "Trucking Only (NAICS 484)",
        "Warehousing Only (NAICS 493)",
    ],
    index=0,
)
ind_map = {
    "Trucking + Warehousing (484 + 493)": ["484", "493"],
    "Trucking Only (NAICS 484)": ["484"],
    "Warehousing Only (NAICS 493)": ["493"],
}
selected_inds = ind_map[industry_choice]

max_metros = int(regions_df["is_metro"].sum())
top_n = st.sidebar.slider(
    "Top-N Largest Freight Metros (Cutoff)",
    min_value=5,
    max_value=max_metros,
    value=15,
    step=1,
    help="Test sensitivity from Top 5 all the way up to all qualifying U.S. metros!",
)
shortlist_k = st.sidebar.slider(
    "Shortlist Count (Top K by Gap Index)",
    min_value=3,
    max_value=min(10, top_n),
    value=min(5, top_n),
    step=1,
)
min_cov = st.sidebar.slider(
    "Minimum Establishment Coverage (%)",
    min_value=50,
    max_value=95,
    value=80,
    step=5,
)

st.sidebar.markdown("---")
st.sidebar.header("💰 Financial What-If Simulator")
st.sidebar.caption("Illustrative 10-year leased DC model (edit assumptions live):")
dc_sqft = st.sidebar.slider("DC Size (sq ft)", 100_000, 500_000, 250_000, 25_000)
rev_per_sqft = st.sidebar.slider("Gross Revenue at 100% Util ($/sq ft/yr)", 10.0, 24.0, 16.0, 0.5)
cost_per_sqft = st.sidebar.slider("Lease + Fixed OpEx ($/sq ft/yr)", 8.0, 18.0, 11.8, 0.2)
shortlist_util = st.sidebar.slider("Shortlist Market Utilization (%)", 70, 98, 90, 1)
avoid_util = st.sidebar.slider("Avoid-Market Utilization (%)", 50, 88, 70, 1)
avoid_price_disc = st.sidebar.slider("Oversupply Pricing Discount (%)", 0, 15, 6, 1)
discount_rate = st.sidebar.slider("Discount Rate / WACC (%)", 5.0, 12.0, 8.0, 0.5)

metros_df, top_n_df, us_stats, c484_df, pay_lev_df = build_what_if_metrics(
    faf_df,
    qcew_df,
    xwalk_df,
    regions_df,
    yr_start,
    yr_end,
    selected_inds,
    float(min_cov),
    top_n,
    shortlist_k,
)

# ---------------------------------------------------------------------------
# 4. EXECUTIVE HEADER & LIVE KPI STRIP
# ---------------------------------------------------------------------------
displayed_n = len(top_n_df)
st.title("🚚 U.S. Distribution Center Siting & Freight–Labor Gap Command Center")
st.caption(
    f"Live MySQL analytics ({yr_start}–{yr_end}) • {industry_choice} • "
    f"Showing Top {displayed_n} of {us_stats['metro_count']} qualifying U.S. metros "
    f"(capturing **{us_stats['top_n_share']:.1f}%** of metro inbound truck tons)"
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(
    f"U.S. Freight Growth ({yr_start}–{yr_end})",
    f"{us_stats['us_tons_pct']:+.1f}%",
    help="Inbound domestic + import truck tonnage change",
)
k2.metric(
    "U.S. Logistics Job Growth",
    f"{us_stats['us_emp_pct']:+.1f}%",
    help=f"Private payroll employment ({industry_choice})",
)
k3.metric(
    "National Gap Benchmark",
    f"{us_stats['us_gap']:+.1f} pts",
    help="Truck-ton growth % minus logistics job growth %",
)
k4.metric(
    f"Top {displayed_n} Tonnage Share",
    f"{us_stats['top_n_share']:.1f}%",
    f"Min {top_n_df['tons_k_end'].min()/1000:.1f}M tons" if not top_n_df.empty else None,
)
top_leader = top_n_df.iloc[0] if not top_n_df.empty else None
k5.metric(
    "#1 Tightest Major Hub",
    top_leader["faf_name"].split(" (")[0] if top_leader is not None else "N/A",
    f"{top_leader['gap_index']:+.1f} pts" if top_leader is not None else None,
)

# ---------------------------------------------------------------------------
# 5. FOUR EXECUTIVE STORY TABS
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs([
    "1️⃣ Market Screen & 45° Parity",
    "2️⃣ Tightness & 2018 Baseline",
    "3️⃣ Facility & Commodity Mix",
    "4️⃣ Fleet Fragmentation & What-If ROI",
])

TIER_COLORS = {
    f"Top-{shortlist_k} Shortlist (Tightest)": GREEN,
    "Top-N Selective (Above U.S. Gap)": "#D97706",
    "Top-N Oversupplied (Avoid Long-Term)": RED,
    "Small / Specialized Above Parity": BLUE,
    "Other U.S. Metros": GRAY,
}

# === TAB 1: MARKET SCREEN & 45° PARITY ===
with tab1:
    c_left, c_right = st.columns([1.0, 1.25])

    with c_left:
        st.subheader(f"Top {top_n} Metros Ranked by Gap Index")
        bar_df = top_n_df.sort_values("gap_index", ascending=True).copy()
        fig_bar = px.bar(
            bar_df,
            x="gap_index",
            y="faf_name",
            orientation="h",
            color="tier",
            color_discrete_map=TIER_COLORS,
            text=bar_df["gap_index"].map(lambda v: f"{v:+.1f}"),
            hover_data={
                "tonnage_rank": True,
                "tons_k_end": ":,.0f",
                "tons_growth_pct": ":.1f",
                "emp_growth_pct": ":.1f",
                "tier": False,
            },
            labels={
                "gap_index": "Freight–Labor Gap Index (pts)",
                "faf_name": "",
                "tons_k_end": "Inbound Tons (000s)",
            },
        )
        fig_bar.add_vline(
            x=us_stats["us_gap"],
            line_dash="dash",
            line_color=RED,
            annotation_text=f"U.S. Gap ({us_stats['us_gap']:.1f})",
            annotation_position="top left",
        )
        fig_bar.add_vline(x=0, line_color="black", line_width=1)
        fig_bar.update_layout(
            height=max(460, min(1900, displayed_n * 24)),
            showlegend=False,
            margin=dict(l=10, r=20, t=20, b=30),
        )
        fig_bar.update_traces(textposition="outside")
        st.plotly_chart(fig_bar, width='stretch')

    with c_right:
        st.subheader("45° Growth Parity (Hover Any Bubble for Exact Stats)")
        plot_m = metros_df.copy()
        plot_m["bubble_size"] = plot_m["tons_k_end"] / 1000.0  # Millions of tons
        fig_scat = px.scatter(
            plot_m,
            x="emp_growth_pct",
            y="tons_growth_pct",
            size="bubble_size",
            size_max=34,
            color="tier",
            color_discrete_map=TIER_COLORS,
            hover_name="faf_name",
            hover_data={
                "tonnage_rank": True,
                "bubble_size": ":.1f",
                "tons_growth_pct": ":.1f",
                "emp_growth_pct": ":.1f",
                "gap_index": ":.1f",
                "emp_start": ":,.0f",
                "emp_end": ":,.0f",
                "tier": False,
            },
            labels={
                "emp_growth_pct": f"Logistics Job Growth ({yr_start}–{yr_end}, %)",
                "tons_growth_pct": f"Inbound Truck Ton Growth ({yr_start}–{yr_end}, %)",
                "bubble_size": f"{yr_end} Tons (M)",
            },
        )
        x_lo = min(-30, float(plot_m["emp_growth_pct"].min()) - 5)
        x_hi = float(plot_m["emp_growth_pct"].max()) + 10
        fig_scat.add_trace(
            go.Scatter(
                x=[x_lo, x_hi],
                y=[x_lo, x_hi],
                mode="lines",
                line=dict(color="black", dash="dash", width=1.2),
                name="45° Parity (Freight = Jobs)",
            )
        )
        fig_scat.add_hline(y=0, line_dash="dot", line_color="#64748B", line_width=1)
        fig_scat.add_vline(x=0, line_dash="dot", line_color="#64748B", line_width=1)
        fig_scat.update_layout(
            height=540,
            xaxis_range=[x_lo, min(x_hi, 185)],
            yaxis_range=[
                min(-18, float(plot_m["tons_growth_pct"].min()) - 3),
                max(22, float(plot_m["tons_growth_pct"].max()) + 3),
            ],
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
            margin=dict(l=10, r=10, t=55, b=30),
        )
        st.plotly_chart(fig_scat, width='stretch')

    # Cutoff comparison strip answering "Why Top 15 vs 10 or 20?"
    st.markdown("#### Cutoff Sensitivity Check (Top 10 vs. Top 15 vs. Top 20)")
    sens_rows = []
    tot_tons = metros_df["tons_k_end"].sum()
    for n_cut in (10, 15, 20):
        sub_c = metros_df[metros_df["tonnage_rank"] <= n_cut]
        leaders = sub_c.sort_values("gap_index", ascending=False).head(shortlist_k)
        sens_rows.append(
            {
                "Cutoff": f"Top {n_cut}" + (" (Current)" if n_cut == top_n else ""),
                "Share of Metro Tons": f"{sub_c['tons_k_end'].sum() / tot_tons * 100:.1f}%",
                "Smallest Metro Included": f"{sub_c['tons_k_end'].min()/1000:.1f}M tons",
                f"Top {shortlist_k} Shortlist Under Cutoff": ", ".join(
                    f"{r['faf_name'].split(' (')[0]} ({r['gap_index']:+.1f})"
                    for _, r in leaders.iterrows()
                ),
            }
        )
    st.dataframe(pd.DataFrame(sens_rows), width='stretch', hide_index=True)

# === TAB 2: LABOR TIGHTNESS & 2018 BASELINE CHECK ===
with tab2:
    pay_label = (
        "Real Pay Growth (CPI-U Adjusted, %)"
        if us_stats["use_cpi"]
        else "Nominal Average Pay Growth (%)"
    )
    st.subheader("Structural Tightness vs. Baseline Capacity (Levels + Changes)")
    if not us_stats["use_cpi"]:
        st.info("Note: CPI-U deflation is applied specifically to the full 2018–2023 window; custom sub-windows show nominal wage growth.")

    t_left, t_right = st.columns([1.15, 1.0])
    with t_left:
        tight_df = top_n_df.copy()
        tight_df["tight_status"] = np.where(
            (tight_df["tons_per_worker_chg_pct"] > us_stats["us_tpw_chg"])
            & (tight_df["pay_growth_pct"] > us_stats["us_pay_chg"]),
            "Tight Labor (Beats U.S. on Load & Pay)",
            "Below U.S. Tightness Hurdle",
        )
        fig_t = px.scatter(
            tight_df,
            x="tons_per_worker_chg_pct",
            y="pay_growth_pct",
            color="tier",
            color_discrete_map=TIER_COLORS,
            size=tight_df["is_shortlist"].map({True: 18, False: 9}),
            hover_name="faf_name",
            hover_data={
                "tons_per_worker_start": ":,.0f",
                "tons_per_worker_end": ":,.0f",
                "tons_per_worker_chg_pct": ":.1f",
                "pay_growth_pct": ":.1f",
                "tight_status": True,
                "tier": False,
            },
            labels={
                "tons_per_worker_chg_pct": "Change in Inbound Tons per Worker (%)",
                "pay_growth_pct": pay_label,
            },
        )
        fig_t.add_vline(x=us_stats["us_tpw_chg"], line_dash="dash", line_color=SLATE)
        fig_t.add_hline(y=us_stats["us_pay_chg"], line_dash="dash", line_color=SLATE)
        fig_t.add_annotation(
            x=0.98, y=0.98, xref="paper", yref="paper",
            text="<b>TIGHT LABOR QUADRANT</b><br>Heavier load + rising pay",
            showarrow=False, font=dict(color=GREEN, size=11), align="right",
        )
        fig_t.update_layout(height=480, legend=dict(orientation="h", y=1.08), margin=dict(l=10, r=10, t=40, b=30))
        st.plotly_chart(fig_t, width='stretch')

    with t_right:
        st.markdown(f"**Baseline Workload Check ({yr_start} vs. {yr_end})**")
        st.caption("Helps verify whether low-growth shortlist hubs were tight rather than already oversupplied at baseline.")
        disp_t = top_n_df[
            [
                "faf_name",
                "tons_per_worker_start",
                "tons_per_worker_end",
                "tons_per_worker_chg_pct",
                "pay_growth_pct",
                "gap_index",
            ]
        ].rename(
            columns={
                "faf_name": "Metro",
                "tons_per_worker_start": f"Tons/Worker ({yr_start})",
                "tons_per_worker_end": f"Tons/Worker ({yr_end})",
                "tons_per_worker_chg_pct": "Load Δ (%)",
                "pay_growth_pct": "Pay Δ (%)",
                "gap_index": "Gap (pts)",
            }
        )
        st.dataframe(
            disp_t.style.format(
                {
                    f"Tons/Worker ({yr_start})": "{:,.0f}",
                    f"Tons/Worker ({yr_end})": "{:,.0f}",
                    "Load Δ (%)": "{:+.1f}%",
                    "Pay Δ (%)": "{:+.1f}%",
                    "Gap (pts)": "{:+.1f}",
                }
            ),
            height=430,
            width='stretch',
            hide_index=True,
        )

# === TAB 3: FACILITY DESIGN & COMMODITY MIX ===
with tab3:
    st.subheader("Inbound Cargo Composition & Facility Engineering Spec")
    inc_bulk = st.checkbox("Include non-warehousable bulk freight (gravel, coal, crude fuel)", value=False)

    faf_mix = (
        faf_df[faf_df["year"] == yr_end]
        .merge(sctg_df, on="sctg2")
        .merge(top_n_df[["faf_zone", "faf_name", "gap_index", "is_shortlist"]], on="faf_zone")
    )
    if not inc_bulk:
        faf_mix = faf_mix[faf_mix["storage_class"] != "Bulk (non-warehouse)"]

    classes_order = (
        ["Cold-chain", "Secure / high-value", "General dry", "Bulk (non-warehouse)"]
        if inc_bulk
        else ["Cold-chain", "Secure / high-value", "General dry"]
    )
    mix_tbl = (
        faf_mix.pivot_table(
            index="faf_name",
            columns="storage_class",
            values="tons_thousand",
            aggfunc="sum",
            fill_value=0.0,
        )
        .reindex(columns=classes_order, fill_value=0.0)
    )
    mix_pct = mix_tbl.div(mix_tbl.sum(axis=1), axis=0) * 100
    ordered_names = top_n_df.sort_values("gap_index", ascending=False)["faf_name"].tolist()
    mix_pct = mix_pct.reindex(ordered_names).reset_index()
    mix_melt = mix_pct.melt(id_vars="faf_name", var_name="Storage Class", value_name="Share (%)")

    c_mix, c_drill = st.columns([1.25, 1.0])
    with c_mix:
        fig_mix = px.bar(
            mix_melt,
            x="Share (%)",
            y="faf_name",
            color="Storage Class",
            orientation="h",
            category_orders={"faf_name": ordered_names},
            color_discrete_map={
                "Cold-chain": "#3B82F6",
                "Secure / high-value": "#DC2626",
                "General dry": "#F59E0B",
                "Bulk (non-warehouse)": "#64748B",
            },
            hover_data={"Share (%)": ":.1f"},
        )
        fig_mix.update_layout(
            barmode="stack",
            height=max(460, top_n * 27),
            xaxis_range=[0, 100],
            yaxis_title="",
            legend=dict(orientation="h", y=1.07),
            margin=dict(l=10, r=10, t=40, b=30),
        )
        st.plotly_chart(fig_mix, width='stretch')

    with c_drill:
        drill_metro = st.selectbox("Inspect Top Inbound Commodities for Metro:", ordered_names, index=0)
        drill_df = (
            faf_mix[faf_mix["faf_name"] == drill_metro]
            .sort_values("tons_thousand", ascending=False)
            .head(8)
        )
        fig_drill = px.bar(
            drill_df.sort_values("tons_thousand", ascending=True),
            x="tons_thousand",
            y="commodity_title",
            color="storage_class",
            orientation="h",
            color_discrete_map={
                "Cold-chain": "#3B82F6",
                "Secure / high-value": "#DC2626",
                "General dry": "#F59E0B",
                "Bulk (non-warehouse)": "#64748B",
            },
            labels={"tons_thousand": f"{yr_end} Inbound Tons (000s)", "commodity_title": ""},
        )
        fig_drill.update_layout(height=420, showlegend=True, legend=dict(orientation="h", y=-0.22), margin=dict(l=10, r=10, t=20, b=30))
        st.plotly_chart(fig_drill, width='stretch')

# === TAB 4: FLEET FRAGMENTATION, CDL LEVERAGE & WHAT-IF ROI ===
with tab4:
    st.subheader("Carrier Fragmentation, CDL Leverage & Live 10-Year DC Economics")
    f_left, f_right = st.columns(2)

    with f_left:
        st.markdown("**1. Carrier Fragmentation (Private Trucking NAICS 484)**")
        c_melt = c484_df.reset_index().melt(
            id_vars="year",
            value_vars=["estabs_idx", "jobs_idx"],
            var_name="Metric",
            value_name="Index",
        )
        c_melt["Metric"] = c_melt["Metric"].map(
            {"estabs_idx": "Trucking Sites (Establishments)", "jobs_idx": "Trucking Payroll Jobs"}
        )
        fig_frag = px.line(
            c_melt,
            x="year",
            y="Index",
            color="Metric",
            markers=True,
            color_discrete_map={
                "Trucking Sites (Establishments)": "#7C3AED",
                "Trucking Payroll Jobs": "#D97706",
            },
            labels={"Index": f"Index ({yr_start} = 100)", "year": "Year"},
        )
        fig_frag.add_hline(y=100, line_dash="dash", line_color="#94A3B8")
        fig_frag.update_layout(height=320, legend=dict(orientation="h", y=1.12), margin=dict(l=10, r=10, t=35, b=20))
        st.plotly_chart(fig_frag, width='stretch')
        st.caption(
            f"Average carrier site size shrank from **{c484_df.loc[yr_start, 'avg_size']:.1f}** "
            f"to **{c484_df.loc[yr_end, 'avg_size']:.1f} workers** — micro-fleets rely on external CDL schools."
        )

    with f_right:
        st.markdown(f"**2. Highest Cargo-per-Payroll-Dollar Hubs ({yr_end})**")
        lev_top = pay_lev_df.nlargest(10, "tons_per_wage_dollar").sort_values("tons_per_wage_dollar")
        fig_lev = px.bar(
            lev_top,
            x="tons_per_wage_dollar",
            y="faf_name",
            orientation="h",
            color_discrete_sequence=[BLUE],
            text=lev_top["tons_per_wage_dollar"].map(lambda v: f"{v:.3f}"),
            labels={"tons_per_wage_dollar": "Inbound Tons / Payroll Dollar ($)", "faf_name": ""},
        )
        fig_lev.update_traces(textposition="outside")
        fig_lev.update_layout(height=340, margin=dict(l=10, r=30, t=10, b=20))
        st.plotly_chart(fig_lev, width='stretch')

    st.markdown("---")
    st.markdown("**3. Illustrative 10-Year Leased DC What-If Financial Model**")
    r = discount_rate / 100.0
    pv_factor = sum(1 / ((1 + r) ** t) for t in range(1, 11))
    breakeven_util = (cost_per_sqft / rev_per_sqft) * 100

    short_annual_ebitda = dc_sqft * (rev_per_sqft * (shortlist_util / 100.0) - cost_per_sqft)
    avoid_eff_rev = rev_per_sqft * (1 - avoid_price_disc / 100.0) * (avoid_util / 100.0)
    avoid_annual_ebitda = dc_sqft * (avoid_eff_rev - cost_per_sqft)

    short_npv_m = (short_annual_ebitda * pv_factor) / 1e6
    avoid_npv_m = (avoid_annual_ebitda * pv_factor) / 1e6
    spread_m = short_npv_m - avoid_npv_m

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Break-Even Utilization", f"{breakeven_util:.1f}%")
    m2.metric("Shortlist DC 10-Yr NPV", f"${short_npv_m:+.2f}M", f"${short_annual_ebitda/1e6:+.2f}M/yr EBITDA")
    m3.metric("Avoid-Market DC 10-Yr NPV", f"${avoid_npv_m:+.2f}M", f"${avoid_annual_ebitda/1e6:+.2f}M/yr EBITDA")
    m4.metric("Value of Siting Right (Per DC)", f"${spread_m:+.2f}M", f"~${spread_m * 4:+.1f}M across 4 sites")

    npv_df = pd.DataFrame(
        {
            "Scenario": ["Shortlisted Tight Market", "Oversupplied Avoid Market"],
            "10-Year NPV ($M)": [short_npv_m, avoid_npv_m],
            "Color": [GREEN, RED],
        }
    )
    fig_npv = px.bar(
        npv_df,
        x="Scenario",
        y="10-Year NPV ($M)",
        color="Scenario",
        color_discrete_map={
            "Shortlisted Tight Market": GREEN,
            "Oversupplied Avoid Market": RED,
        },
        text=npv_df["10-Year NPV ($M)"].map(lambda v: f"${v:+.2f}M"),
    )
    fig_npv.add_hline(y=0, line_color="black", line_width=1)
    fig_npv.update_traces(textposition="outside")
    fig_npv.update_layout(height=300, showlegend=False, margin=dict(l=10, r=10, t=20, b=20))
    st.plotly_chart(fig_npv, width='stretch')
    st.caption(
        "Illustrative sensitivity model using sidebar lease/utilization inputs (this dataset does not include real-estate rent or construction cost tables)."
    )
