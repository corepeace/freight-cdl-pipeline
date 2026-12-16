"""
Interactive Executive Command Center — Warehouse Site Check
(Freight Demand, Labor Capacity, Carrier Market & Lease Economics, 2018–2025).

Connects live to Azure MySQL via Question/analytics_core.py (SQLAlchemy + TLS),
reuses the exact canonical balanced-panel and log-growth formulas shared across
all repo scripts and SQL queries, and adds county drill-downs, one-click
market memos, and an illustrative lease + staffing sensitivity calculator.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from fpdf import FPDF

ROOT = Path(__file__).resolve().parent
QUESTION_DIR = ROOT / "Question"
if str(QUESTION_DIR) not in sys.path:
    sys.path.insert(0, str(QUESTION_DIR))

from analytics_core import (  # noqa: E402
    AMBER,
    BLUE,
    GRAY,
    GREEN,
    RED,
    SLATE,
    compute_metro_panel,
    load_warehouse_tables,
)

# ---------------------------------------------------------------------------
# PAGE CONFIG & MINIMAL EXECUTIVE STYLING
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Warehouse Site Check | Freight & Labor Decision Center",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.3rem; padding-bottom: 2rem; }
    div[data-testid="stMetric"] {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 12px 16px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# 1. CACHED LIVE WAREHOUSE EXTRACTION
# ---------------------------------------------------------------------------
@st.cache_data(
    ttl=3600,
    show_spinner="Loading live warehouse tables from Azure MySQL (2018–2025)...",
)
def get_warehouse_data():
    return load_warehouse_tables()


try:
    tables = get_warehouse_data()
except Exception as exc:
    st.error(f"Could not connect to live MySQL database: {exc}")
    st.info("Verify CrossWalk/db_config.env (or DATABASE_URL) is configured and reachable.")
    st.stop()


# ---------------------------------------------------------------------------
# 2. SIDEBAR: EXECUTIVE CONTROLS + COLLAPSED METHODOLOGY FILTERS
# ---------------------------------------------------------------------------
st.sidebar.header("🎯 Decision Controls")

with st.sidebar.expander("⚙️ Methodology & Data Filters (Advanced)", expanded=False):
    yr_start, yr_end = st.select_slider(
        "Freight & Labor Comparison Window",
        options=[2018, 2019, 2020, 2021, 2022, 2023, 2024],
        value=(2018, 2024),
    )
    if yr_start >= yr_end:
        st.warning("Start year must precede end year; adjusting end year.")
        yr_end = min(2024, yr_start + 1)

    warehousable_only = st.checkbox(
        "Warehousable cargo only (excludes gravel, coal, crude, live animals)",
        value=True,
    )
    interzone_only = st.checkbox(
        "Inter-zone shipments only (excludes intrazone local hauls)",
        value=True,
    )
    include_export = st.checkbox(
        "Include export staging flows (FAF trade_type = 3)",
        value=False,
    )

    mode_options = {
        "Truck (1)": "1",
        "Rail (2)": "2",
        "Intermodal / Multiple (5)": "5",
    }
    selected_mode_labels = st.multiselect(
        "Freight Transport Modes (FAF5)",
        options=list(mode_options.keys()),
        default=list(mode_options.keys()),
    )
    selected_modes = tuple(mode_options[m] for m in selected_mode_labels) or ("1",)

    industry_choice = st.selectbox(
        "Workforce Scope (BLS QCEW)",
        [
            "Trucking + Warehousing (484 + 493)",
            "Trucking Only (NAICS 484)",
            "Warehousing Only (NAICS 493)",
        ],
        index=0,
    )
    ind_map = {
        "Trucking + Warehousing (484 + 493)": ("484", "493"),
        "Trucking Only (NAICS 484)": ("484",),
        "Warehousing Only (NAICS 493)": ("493",),
    }
    selected_inds = ind_map[industry_choice]

    max_metros = int(tables["regions"]["is_metro"].sum())
    top_n = st.slider(
        "Market Scale Cutoff (Top N Freight Metros)",
        min_value=5,
        max_value=max_metros,
        value=15,
        step=1,
    )
    shortlist_k = st.slider(
        "Shortlist Count (Top K Beating U.S. Benchmark)",
        min_value=3,
        max_value=min(10, top_n),
        value=min(5, top_n),
        step=1,
    )
    min_cov = st.slider(
        "Minimum County Establishment Coverage (%)",
        min_value=50,
        max_value=95,
        value=80,
        step=5,
    )

metros_df, top_n_df, us_stats, cnty_df = compute_metro_panel(
    tables,
    start_yr=yr_start,
    end_yr=yr_end,
    industries=selected_inds,
    modes=selected_modes,
    warehousable_only=warehousable_only,
    interzone_only=interzone_only,
    include_export_staging=include_export,
    min_coverage_pct=float(min_cov),
    top_n=top_n,
    shortlist_k=shortlist_k,
)

# Market focus selector (syncs County Drill-Down, Commodity Drill-Down & Memo Download)
market_choices = top_n_df["faf_name"].tolist() + [
    n for n in metros_df.sort_values("tons_k_end", ascending=False)["faf_name"].tolist()
    if n not in set(top_n_df["faf_name"])
]
selected_market = st.sidebar.selectbox(
    "Focus Market (County Drill-Down & Memo)",
    options=market_choices if market_choices else ["None"],
    index=0,
)

focus_row = (
    metros_df[metros_df["faf_name"] == selected_market].iloc[0]
    if not metros_df.empty and selected_market in set(metros_df["faf_name"])
    else None
)
default_wage = (
    float(round(focus_row["avg_pay_end"] / 1000.0, 1))
    if focus_row is not None and pd.notna(focus_row["avg_pay_end"])
    else 60.0
)

st.sidebar.markdown("---")
st.sidebar.header("💼 Illustrative Lease Calculator")
st.sidebar.caption("Real estate rent & CapEx vary by broker quote; edit assumptions live:")
dc_sqft = st.sidebar.slider("Warehouse Size (sq ft)", 100_000, 600_000, 250_000, 25_000)
rev_per_sqft = st.sidebar.slider("Revenue at Full Capacity ($/sq ft/yr)", 12.0, 28.0, 19.0, 0.5)
lease_opex_sqft = st.sidebar.slider("Rent + Fixed OpEx excl. Labor ($/sq ft/yr)", 6.0, 16.0, 9.8, 0.2)
headcount = st.sidebar.slider(
    "On-Site Workforce Needed (headcount at 90% util)",
    30,
    250,
    85,
    5,
    help="Staff needed at 90% utilization (25% supervisors/maintenance fixed + 75% scales with volume).",
)
local_wage_k = st.sidebar.slider(
    "Annual Loaded Wage per Worker ($K/yr)",
    40.0,
    110.0,
    min(110.0, max(40.0, round(default_wage * 1.15, 1))),
    1.0,
    help="Defaults to ~1.15x local BLS avg pay (including benefits/payroll tax) for the Focus Market.",
)
wage_premium_pct = st.sidebar.slider("Tight-market wage premium (%)", 0, 12, 6, 1)
capex_m = st.sidebar.slider("Year-0 Racking & Fit-Out CapEx ($M)", 0.5, 8.0, 2.5, 0.25)
ramp_months = st.sidebar.slider("Year-1 Utilization Ramp-Up (months)", 0, 12, 6, 1)
shortlist_util = st.sidebar.slider("Scenario A utilization (%)", 70, 98, 90, 1)
avoid_util = st.sidebar.slider("Scenario B utilization (%)", 50, 88, 72, 1)
avoid_disc = st.sidebar.slider("Oversupplied Rate Discount (%)", 0, 15, 6, 1)
discount_rate = st.sidebar.slider("Discount Rate / WACC (%)", 5.0, 12.0, 8.0, 0.5)
st.sidebar.caption("Utilization levels above are editable scenario assumptions, not derived from freight or labor data.")


# ---------------------------------------------------------------------------
# HELPER: EXECUTIVE MARKET MEMO BUILDER
# ---------------------------------------------------------------------------
def build_market_memo(row: pd.Series, cnty_sub: pd.DataFrame) -> str:
    city = row["faf_name"]
    freight_scope = "Warehousable freight (excl. bulk)" if warehousable_only else "All FAF freight"
    lines = [
        f"# Warehouse Site Check — Executive Market Memo: {city}",
        "",
        f"- **Study Window:** {yr_start}–{yr_end} | **Scope:** {freight_scope} | **Modes:** {', '.join(selected_mode_labels)}",
        f"- **Classification Tier:** {row['tier']} (National Tonnage Rank #{int(row['tonnage_rank'])})",
        "",
        "## 1. Demand vs. Labor Scorecard",
        f"- **{yr_end} Inbound Volume:** {row['tons_k_end']/1000:,.1f}M tons ({row['rail_intermodal_share_pct']:.1f}% rail + intermodal)",
        f"- **Freight Growth ({yr_start}–{yr_end}):** {row['tons_log_pct']:+.1f} log pts ({row['tons_growth_pct']:+.1f}% simple)",
        f"- **Logistics Job Growth ({yr_start}–{yr_end}):** {row['emp_log_pct']:+.1f} log pts ({row['emp_growth_pct']:+.1f}% simple)",
        f"- **Hiring vs. Freight Gap:** {row['gap_log_pts']:+.1f} log pts (U.S. average: {us_stats['us_gap_log']:+.1f} pts)",
        "",
        "## 2. Staffing & Carrier Market Signals",
        f"- **Workload Intensity:** {row['tons_per_worker_end']:,.0f} tons/worker ({row['tons_per_worker_chg_pct']:+.1f}% vs. {yr_start})",
        f"- **BLS Real Avg Pay Change (CPI-U adjusted):** {row['real_pay_growth_pct']:+.1f}% ({yr_end} nominal avg pay: ${row['avg_pay_end']:,.0f}/yr)",
        f"- **Refrigerated Warehousing (BLS NAICS 493120):** {row['cold_wh_emp']:,.0f} jobs "
        f"({int(row['cold_wh_rep_counties'])} of {int(row['zone_total_counties'])} counties reporting)",
        f"- **Technical & trade schools (NAICS 611519, includes CDL):** {row['trade_school_sites']:,.0f} sites",
        f"- **FMCSA Active For-Hire Carriers:** {row['forhire_carriers']:,.0f} carriers ({row['owner_op_carriers']:,.0f} single-truck owner-operators)",
        f"- **Balanced-Panel Establishment Coverage:** {row['coverage_pct']:.1f}%",
        "",
        "## 3. County Footprint Summary",
    ]
    if cnty_sub.empty:
        lines.append("- No balanced counties met criteria for this zone.")
    else:
        for _, cr in cnty_sub.sort_values("emp_end", ascending=False).head(10).iterrows():
            lines.append(
                f"- **{cr['area_title']} ({cr['area_fips']})**: {cr['emp_end']:,.0f} jobs "
                f"({cr['emp_log_chg']:+.1f} log pts), Avg Pay ${cr['pay_end']:,.0f}, "
                f"{cr['forhire_carriers']:,.0f} for-hire FMCSA carriers"
            )
    lines += [
        "",
        "---",
        "*Generated from Warehouse Site Check (FAF5.7.1 + BLS QCEW + BLS CPI-U + DOT FMCSA Census, Azure MySQL).*",
    ]
    return "\n".join(lines)


def build_market_memo_pdf(memo_md: str) -> bytes:
    """Render the Markdown market memo into a clean formatted PDF via fpdf2."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    clean_map = {"–": "-", "—": "--", "−": "-", "→": "->", "≥": ">=", "≤": "<=", "•": "*", "★": "*", "Δ": "Chg"}

    def _safe(s: str) -> str:
        for k, v in clean_map.items():
            s = s.replace(k, v)
        return s.replace("**", "").encode("latin-1", errors="replace").decode("latin-1")

    for raw in memo_md.splitlines():
        line = _safe(raw.strip())
        if not line or line == "---":
            pdf.ln(3)
            continue
        pdf.set_x(pdf.l_margin)
        if line.startswith("# "):
            pdf.set_font("Helvetica", "B", 14)
            pdf.multi_cell(pdf.epw, 8, line[2:])
            pdf.ln(2)
        elif line.startswith("## "):
            pdf.set_font("Helvetica", "B", 11)
            pdf.ln(2)
            pdf.multi_cell(pdf.epw, 7, line[3:])
        else:
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(pdf.epw, 5.5, line)
    return bytes(pdf.output())


# ---------------------------------------------------------------------------
# HELPER: 10-YEAR LEASE + STAFFING NPV CALCULATOR
# ---------------------------------------------------------------------------
def compute_lease_npv(
    util_pct: float,
    price_disc_pct: float,
    rev_sqft: float,
    lease_sqft: float,
    workers: int,
    wage_k: float,
    init_capex_m: float,
    ramp_mo: int,
    wacc_pct: float,
) -> tuple[float, float, float]:
    """Return (10-yr NPV $M, steady EBITDA $M/yr, breakeven utilization %)."""
    sqft_m = dc_sqft
    core_share = 0.25  # supervisors, maintenance: fixed
    annual_payroll = workers * (wage_k * 1000.0) * (core_share + (1.0 - core_share) * util_pct / 90.0)
    fixed_lease = sqft_m * lease_sqft
    core_payroll = workers * (wage_k * 1000.0) * core_share
    var_payroll_at_100 = workers * (wage_k * 1000.0) * (1.0 - core_share) * (100.0 / 90.0)
    eff_rev_at_100 = sqft_m * rev_sqft * (1.0 - price_disc_pct / 100.0)
    contrib_at_100 = eff_rev_at_100 - var_payroll_at_100
    breakeven_util = ((fixed_lease + core_payroll) / contrib_at_100 * 100.0) if contrib_at_100 > 0 else 999.0

    steady_rev = eff_rev_at_100 * (util_pct / 100.0)
    steady_ebitda = steady_rev - (fixed_lease + annual_payroll)

    # Year-1 ramp penalty: linearly ramp from 30% of steady utilization to 100% over ramp_mo
    if ramp_mo > 0:
        avg_ramp_factor = ((12 - ramp_mo) * 1.0 + ramp_mo * 0.65) / 12.0
    else:
        avg_ramp_factor = 1.0
    yr1_ebitda = steady_rev * avg_ramp_factor - (fixed_lease + annual_payroll)

    r = wacc_pct / 100.0
    pv = -init_capex_m * 1e6 + yr1_ebitda / ((1.0 + r) ** 1)
    for t in range(2, 11):
        pv += steady_ebitda / ((1.0 + r) ** t)
    return pv / 1e6, steady_ebitda / 1e6, breakeven_util


# ---------------------------------------------------------------------------
# 3. EXECUTIVE HEADER & KPI STRIP
# ---------------------------------------------------------------------------
displayed_n = len(top_n_df)
scope_badge = "Warehousable cargo (excl. bulk)" if warehousable_only else "All freight (incl. bulk)"
flow_badge = "Inter-zone flows" if interzone_only else "Inter-zone + intrazone"

st.title("🚚 Warehouse Site Check: Demand vs. Labor Capacity")
st.caption(
    f"Live Azure MySQL ({yr_start}–{yr_end}) • {scope_badge} • {flow_badge} • "
    f"Showing Top {displayed_n} of {us_stats['metro_count']} qualifying U.S. metros "
    f"(capturing **{us_stats['top_n_share']:.1f}%** of metro volume)"
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric(
    f"U.S. Freight Growth ({yr_start}–{yr_end})",
    f"{us_stats['us_tons_log']:+.1f} pts",
    help=f"Log tonnage change across {industry_choice} metros ({us_stats['us_tons_pct']:+.1f}% simple)",
)
k2.metric(
    "U.S. Hiring Growth",
    f"{us_stats['us_emp_log']:+.1f} pts",
    help=f"Canonical balanced-panel job growth ({us_stats['us_emp_pct']:+.1f}% simple)",
)
k3.metric(
    "U.S. Hiring vs. Freight Gap",
    f"{us_stats['us_gap_log']:+.1f} pts",
    help="Freight log growth minus hiring log growth; above this benchmark = tighter staffing",
)
k4.metric(
    f"Top {displayed_n} Volume Share",
    f"{us_stats['top_n_share']:.1f}%",
    f"Min {top_n_df['tons_k_end'].min()/1000:.1f}M tons" if not top_n_df.empty else None,
)
shortlist_top = top_n_df[top_n_df["is_shortlist"]]
top_leader = shortlist_top.iloc[0] if not shortlist_top.empty else (top_n_df.iloc[0] if not top_n_df.empty else None)
k5.metric(
    "#1 Closest to Freight",
    top_leader["faf_name"].split(" (")[0] if top_leader is not None else "N/A",
    f"{top_leader['gap_log_pts']:+.1f} pts" if top_leader is not None else None,
)


# ---------------------------------------------------------------------------
# 4. FOUR PLAIN-LANGUAGE DECISION TABS
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs([
    "Which markets?",
    "Can you staff it?",
    "What should you build?",
    "Drivers and economics",
])

TIER_COLORS = {
    "Closest to freight (Shortlist)": GREEN,
    "Above U.S. benchmark (Selective)": "#86EFAC",
    "Hiring far ahead of freight": RED,
    "Small hubs where freight grew faster": BLUE,
    "Other U.S. metros": GRAY,
}


# === TAB 1: WHICH MARKETS? ===
with tab1:
    c_left, c_right = st.columns([1.0, 1.25])

    with c_left:
        st.subheader(f"Top {displayed_n} Markets Ranked by Hiring vs. Freight Gap")
        bar_df = top_n_df.sort_values("gap_log_pts", ascending=True).copy()
        fig_bar = px.bar(
            bar_df,
            x="gap_log_pts",
            y="faf_name",
            orientation="h",
            color="tier",
            color_discrete_map=TIER_COLORS,
            text=bar_df["gap_log_pts"].map(lambda v: f"{v:+.1f}"),
            hover_data={
                "tonnage_rank": True,
                "tons_k_end": ":,.0f",
                "rail_intermodal_share_pct": ":.1f",
                "tons_log_pct": ":.1f",
                "emp_log_pct": ":.1f",
                "tier": False,
            },
            labels={
                "gap_log_pts": "Hiring vs. Freight Gap (log pts)",
                "faf_name": "",
                "tons_k_end": f"{yr_end} Volume (000 tons)",
                "rail_intermodal_share_pct": "Rail+Intermodal Share (%)",
            },
        )
        fig_bar.add_vline(
            x=us_stats["us_gap_log"],
            line_dash="dash",
            line_color=RED,
            annotation_text=f"U.S. avg ({us_stats['us_gap_log']:.1f})",
            annotation_position="top left",
        )
        fig_bar.add_vline(x=0, line_color="black", line_width=1)
        fig_bar.update_layout(
            height=max(460, min(1800, displayed_n * 27)),
            showlegend=False,
            margin=dict(l=10, r=25, t=25, b=30),
        )
        fig_bar.update_traces(textposition="outside")
        st.plotly_chart(fig_bar, width="stretch")

    with c_right:
        st.subheader("Hiring vs. Freight Growth Across All Qualifying Metros")
        plot_m = metros_df.copy()
        plot_m["volume_m_tons"] = plot_m["tons_k_end"] / 1000.0
        fig_scat = px.scatter(
            plot_m,
            x="emp_log_pct",
            y="tons_log_pct",
            size="volume_m_tons",
            size_max=34,
            color="tier",
            color_discrete_map=TIER_COLORS,
            hover_name="faf_name",
            hover_data={
                "tonnage_rank": True,
                "volume_m_tons": ":.1f",
                "tons_log_pct": ":.1f",
                "emp_log_pct": ":.1f",
                "gap_log_pts": ":.1f",
                "rail_intermodal_share_pct": ":.1f",
                "tier": False,
            },
            labels={
                "emp_log_pct": f"Logistics Job Growth ({yr_start}–{yr_end}, log %)",
                "tons_log_pct": f"Inbound Freight Growth ({yr_start}–{yr_end}, log %)",
                "volume_m_tons": f"{yr_end} Volume (M tons)",
            },
        )
        x_lo = min(-30.0, float(plot_m["emp_log_pct"].min()) - 4.0)
        x_hi = max(85.0, float(plot_m["emp_log_pct"].max()) + 6.0)
        fig_scat.add_trace(
            go.Scatter(
                x=[x_lo, x_hi],
                y=[x_lo, x_hi],
                mode="lines",
                line=dict(color="black", dash="dash", width=1.2),
                name="1:1 Parity (Freight = Jobs)",
            )
        )
        fig_scat.add_hline(y=0, line_dash="dot", line_color="#64748B", line_width=1)
        fig_scat.add_vline(x=0, line_dash="dot", line_color="#64748B", line_width=1)
        fig_scat.update_layout(
            height=540,
            xaxis_range=[x_lo, min(x_hi, 145)],
            yaxis_range=[
                min(-16.0, float(plot_m["tons_log_pct"].min()) - 3.0),
                max(22.0, float(plot_m["tons_log_pct"].max()) + 3.0),
            ],
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
            margin=dict(l=10, r=10, t=55, b=30),
        )
        st.plotly_chart(fig_scat, width="stretch")

    st.markdown("#### Cutoff Sensitivity Check (Top 10 vs. Top 15 vs. Top 20)")
    sens_rows = []
    tot_tons = metros_df["tons_k_end"].sum()
    for n_cut in (10, 15, 20):
        sub_c = metros_df[metros_df["tonnage_rank"] <= n_cut]
        leaders = (
            sub_c[sub_c["gap_log_pts"] >= us_stats["us_gap_log"]]
            .sort_values("gap_log_pts", ascending=False)
            .head(shortlist_k)
        )
        sens_rows.append(
            {
                "Cutoff": f"Top {n_cut}" + (" (Current)" if n_cut == top_n else ""),
                "Share of Metro Volume": f"{sub_c['tons_k_end'].sum() / tot_tons * 100:.1f}%" if tot_tons else "0%",
                "Smallest Metro Included": f"{sub_c['tons_k_end'].min()/1000:.1f}M tons" if not sub_c.empty else "N/A",
                f"Qualifying Shortlist (<= {shortlist_k} Beating U.S. Avg)": ", ".join(
                    f"{r['faf_name'].split(' (')[0]} ({r['gap_log_pts']:+.1f})"
                    for _, r in leaders.iterrows()
                ),
            }
        )
    st.dataframe(pd.DataFrame(sens_rows), width="stretch", hide_index=True)

    # One-click Market Memo download
    if focus_row is not None:
        focus_cnty = cnty_df[cnty_df["faf_zone"] == focus_row["faf_zone"]].merge(
            tables["counties"][["area_fips", "area_title", "state_name"]],
            on="area_fips",
            how="left",
        )
        memo_md = build_market_memo(focus_row, focus_cnty)
        memo_pdf = build_market_memo_pdf(memo_md)
        col_dl1, col_dl2, col_dl3 = st.columns([1, 1, 2])
        safe_slug = focus_row["faf_name"].split(" (")[0].replace(" ", "_").replace(",", "")
        short_city = focus_row["faf_name"].split(" (")[0]
        with col_dl1:
            st.download_button(
                label=f"📄 Download PDF Memo ({short_city})",
                data=memo_pdf,
                file_name=f"market_memo_{safe_slug}_{yr_start}_{yr_end}.pdf",
                mime="application/pdf",
            )
        with col_dl2:
            st.download_button(
                label="📝 Download Markdown Memo",
                data=memo_md,
                file_name=f"market_memo_{safe_slug}_{yr_start}_{yr_end}.md",
                mime="text/markdown",
            )
        with col_dl3:
            with st.expander("Preview Market Memo before downloading"):
                st.markdown(memo_md)


# === TAB 2: CAN YOU STAFF IT? ===
with tab2:
    st.subheader(
        f"Workload Pressure, CPI-U Real Wages & Carrier Supply ({yr_start}–{yr_end})"
    )
    st.caption(
        f"Wages adjusted using official BLS CPI-U annual averages (`dim_cpi` factor {us_stats['cpi_ratio']:.3f}x for {yr_start}→{yr_end})."
    )

    t_left, t_right = st.columns([1.1, 1.0])
    with t_left:
        tight_df = top_n_df.copy()
        fig_t = px.scatter(
            tight_df,
            x="tons_per_worker_chg_pct",
            y="real_pay_growth_pct",
            color="tier",
            color_discrete_map=TIER_COLORS,
            size=tight_df["is_shortlist"].map({True: 18, False: 9}),
            hover_name="faf_name",
            hover_data={
                "tons_per_worker_start": ":,.0f",
                "tons_per_worker_end": ":,.0f",
                "tons_per_worker_chg_pct": ":.1f",
                "real_pay_growth_pct": ":.1f",
                "trade_school_sites": ":,.0f",
                "tier": False,
            },
            labels={
                "tons_per_worker_chg_pct": "Change in Inbound Tons per Worker (%)",
                "real_pay_growth_pct": f"Real Wage Growth ({yr_start}–{yr_end}, CPI-U %)",
            },
        )
        fig_t.add_vline(x=us_stats["us_tpw_chg"], line_dash="dash", line_color=SLATE)
        fig_t.add_hline(y=us_stats["us_real_pay_chg"], line_dash="dash", line_color=SLATE)
        fig_t.add_annotation(
            x=0.98, y=0.98, xref="paper", yref="paper",
            text="<b>HARDEST TO STAFF</b><br>Heavier relative load + rising real pay",
            showarrow=False, font=dict(color=GREEN, size=11), align="right",
        )
        fig_t.update_layout(height=470, legend=dict(orientation="h", y=1.09), margin=dict(l=10, r=10, t=45, b=30))
        st.plotly_chart(fig_t, width="stretch")

    with t_right:
        st.markdown("**Metro Staffing & Carrier Capacity Table**")
        disp_t = top_n_df[
            [
                "faf_name",
                "avg_pay_end",
                "real_pay_growth_pct",
                "tons_per_worker_chg_pct",
                "trade_school_sites",
                "forhire_carriers",
                "owner_op_carriers",
            ]
        ].rename(
            columns={
                "faf_name": "Market",
                "avg_pay_end": f"{yr_end} Avg Pay",
                "real_pay_growth_pct": "Real Pay Δ",
                "tons_per_worker_chg_pct": "Load/Worker Δ",
                "trade_school_sites": "Tech & Trade Schools (CDL incl.)",
                "forhire_carriers": "FMCSA For-Hire Carriers",
                "owner_op_carriers": "Owner-Ops",
            }
        )
        st.dataframe(
            disp_t.style.format(
                {
                    f"{yr_end} Avg Pay": "${:,.0f}",
                    "Real Pay Δ": "{:+.1f}%",
                    "Load/Worker Δ": "{:+.1f}%",
                    "Tech & Trade Schools (CDL incl.)": "{:,.0f}",
                    "FMCSA For-Hire Carriers": "{:,.0f}",
                    "Owner-Ops": "{:,.0f}",
                }
            ),
            height=430,
            width="stretch",
            hide_index=True,
        )

    # COUNTY DRILL-DOWN INSIDE SELECTED METRO
    st.markdown("---")
    st.subheader(f"🔎 County-Level Workforce & Carrier Drill-Down: {selected_market}")
    if focus_row is not None:
        c_sub = (
            cnty_df[cnty_df["faf_zone"] == focus_row["faf_zone"]]
            .merge(
                tables["counties"][["area_fips", "area_title", "state_name"]],
                on="area_fips",
                how="left",
            )
            .sort_values("emp_end", ascending=False)
            .copy()
        )
        c_sub["county_label"] = c_sub["area_title"].fillna(c_sub["area_fips"])
        c_sub["owner_op_pct"] = np.where(
            c_sub["forhire_carriers"] > 0,
            c_sub["owner_op_carriers"] / c_sub["forhire_carriers"] * 100.0,
            0.0,
        )

        cd1, cd2 = st.columns([1.05, 1.15])
        with cd1:
            fig_cnty = px.scatter(
                c_sub,
                x="emp_log_chg",
                y="pay_end",
                size=c_sub["emp_end"].clip(lower=100),
                size_max=34,
                color="owner_op_pct",
                color_continuous_scale="Viridis",
                hover_name="county_label",
                hover_data={
                    "emp_start": ":,.0f",
                    "emp_end": ":,.0f",
                    "forhire_carriers": ":,.0f",
                    "owner_op_pct": ":.1f",
                    "new_carriers_2024": ":,.0f",
                },
                labels={
                    "emp_log_chg": f"County Job Growth ({yr_start}–{yr_end}, log %)",
                    "pay_end": f"{yr_end} Nominal Avg Annual Pay ($)",
                    "owner_op_pct": "Single-Truck %",
                },
                title="County Wage vs. Hiring Growth (Bubble = Logistics Headcount)",
            )
            fig_cnty.add_vline(x=0, line_dash="dot", line_color="#64748B")
            fig_cnty.update_layout(height=380, margin=dict(l=10, r=10, t=40, b=20))
            st.plotly_chart(fig_cnty, width="stretch")

        with cd2:
            c_disp = c_sub[
                [
                    "county_label",
                    "emp_end",
                    "emp_log_chg",
                    "pay_end",
                    "real_pay_chg_pct",
                    "forhire_carriers",
                    "owner_op_pct",
                    "new_carriers_2024",
                ]
            ].rename(
                columns={
                    "county_label": "County",
                    "emp_end": f"{yr_end} Jobs",
                    "emp_log_chg": "Jobs Δ (log)",
                    "pay_end": "Avg Pay",
                    "real_pay_chg_pct": "Real Pay Δ",
                    "forhire_carriers": "For-Hire Carriers",
                    "owner_op_pct": "Owner-Op %",
                    "new_carriers_2024": "2024 New Entrants",
                }
            )
            st.dataframe(
                c_disp.style.format(
                    {
                        f"{yr_end} Jobs": "{:,.0f}",
                        "Jobs Δ (log)": "{:+.1f}%",
                        "Avg Pay": "${:,.0f}",
                        "Real Pay Δ": "{:+.1f}%",
                        "For-Hire Carriers": "{:,.0f}",
                        "Owner-Op %": "{:.1f}%",
                        "2024 New Entrants": "{:,.0f}",
                    }
                ),
                height=380,
                width="stretch",
                hide_index=True,
            )


# === TAB 3: WHAT SHOULD YOU BUILD? ===
with tab3:
    st.subheader(f"Cargo Composition, Facility Type & Mode Access ({yr_end})")
    inc_bulk = st.checkbox(
        "Show non-warehousable bulk freight too (live animals, gravel, coal, crude)",
        value=False,
    )

    faf_raw = tables["faf"]
    faf_sub = faf_raw[
        (faf_raw["year"] == yr_end)
        & (faf_raw["is_preliminary"] == 0)
        & (faf_raw["dms_mode"].isin(selected_modes))
    ].copy()
    if interzone_only:
        inb_mask = ((faf_sub["flow_type"] == "domestic") & (faf_sub["is_interzone"] == 1)) | (
            faf_sub["flow_type"] == "import"
        )
    else:
        inb_mask = faf_sub["flow_type"].isin(["domestic", "import"])
    if include_export:
        inb_mask = inb_mask | (faf_sub["flow_type"] == "export_staging")
    faf_mix = faf_sub[inb_mask].merge(tables["sctg"], on="sctg2").merge(
        top_n_df[
            [
                "faf_zone", "faf_name", "gap_log_pts", "is_shortlist",
                "cold_wh_emp", "cold_wh_rep_counties", "zone_total_counties",
                "rail_intermodal_share_pct",
            ]
        ],
        on="faf_zone",
    )
    if not inc_bulk:
        faf_mix = faf_mix[faf_mix["storage_class"] != "Bulk (non-warehouse)"]

    classes_order = [
        "Cold-chain (perishable)",
        "Food & beverage (mixed/dry)",
        "Secure / high-value",
        "General dry",
    ] + (["Bulk (non-warehouse)"] if inc_bulk else [])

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
    mix_pct = mix_tbl.div(mix_tbl.sum(axis=1), axis=0) * 100.0
    ordered_names = top_n_df.sort_values("gap_log_pts", ascending=False)["faf_name"].tolist()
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
                "Cold-chain (perishable)": "#2563EB",
                "Food & beverage (mixed/dry)": "#60A5FA",
                "Secure / high-value": RED,
                "General dry": "#E8B04C",
                "Bulk (non-warehouse)": "#64748B",
            },
            hover_data={"Share (%)": ":.1f"},
        )
        fig_mix.update_layout(
            barmode="stack",
            height=max(460, displayed_n * 27),
            xaxis_range=[0, 100],
            yaxis_title="",
            legend=dict(orientation="h", y=1.08),
            margin=dict(l=10, r=10, t=45, b=30),
        )
        st.plotly_chart(fig_mix, width="stretch")

    with c_drill:
        drill_idx = ordered_names.index(selected_market) if selected_market in ordered_names else 0
        drill_metro = st.selectbox("Inspect Top Inbound Commodities:", ordered_names, index=drill_idx)
        d_meta = top_n_df[top_n_df["faf_name"] == drill_metro].iloc[0]
        m_a, m_b = st.columns(2)
        m_a.metric("Rail + Intermodal Share", f"{d_meta['rail_intermodal_share_pct']:.1f}%")
        m_b.metric(
            "Cold Storage Jobs (NAICS 493120)",
            f"{d_meta['cold_wh_emp']:,.0f}",
            f"{int(d_meta['cold_wh_rep_counties'])} of {int(d_meta['zone_total_counties'])} counties reporting",
        )

        drill_df = (
            faf_mix[faf_mix["faf_name"] == drill_metro]
            .groupby(["commodity_title", "storage_class"], as_index=False)["tons_thousand"]
            .sum()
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
                "Cold-chain (perishable)": "#2563EB",
                "Food & beverage (mixed/dry)": "#60A5FA",
                "Secure / high-value": RED,
                "General dry": "#E8B04C",
                "Bulk (non-warehouse)": "#64748B",
            },
            labels={"tons_thousand": f"{yr_end} Inbound Tons (000s)", "commodity_title": ""},
        )
        fig_drill.update_layout(
            height=380,
            showlegend=True,
            legend=dict(orientation="h", y=-0.25),
            margin=dict(l=10, r=10, t=20, b=30),
        )
        st.plotly_chart(fig_drill, width="stretch")


# === TAB 4: DRIVERS AND ECONOMICS ===
with tab4:
    st.subheader("Carrier Market Structure, Payroll Leverage & Illustrative Lease Economics")
    f_left, f_right = st.columns(2)

    with f_left:
        st.markdown("**1. Carrier Fragmentation (Balanced NAICS 484, 2018–2025 + FMCSA)**")
        q484 = tables["qcew"][
            (tables["qcew"]["industry_code"] == "484")
            & (tables["qcew"]["is_bal_2025"] == 1)
            & (tables["qcew"]["year"].between(2018, 2025))
        ]
        c484 = q484.groupby("year")[["annual_avg_estabs", "emp_bal_2025"]].sum().sort_index()
        c484["avg_size"] = c484["emp_bal_2025"] / c484["annual_avg_estabs"]
        c484["estabs_idx"] = c484["annual_avg_estabs"] / c484.loc[2018, "annual_avg_estabs"] * 100.0
        c484["jobs_idx"] = c484["emp_bal_2025"] / c484.loc[2018, "emp_bal_2025"] * 100.0

        c_melt = c484.reset_index().melt(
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
                "Trucking Sites (Establishments)": "#6D28D9",
                "Trucking Payroll Jobs": AMBER,
            },
            labels={"Index": "Index (2018 = 100)", "year": "Year"},
        )
        fig_frag.add_hline(y=100, line_dash="dash", line_color="#94A3B8")
        fig_frag.update_layout(height=320, legend=dict(orientation="h", y=1.14), margin=dict(l=10, r=10, t=35, b=20))
        st.plotly_chart(fig_frag, width="stretch")

        tot_fmcsa = int(tables["fmcsa"]["forhire_carriers"].sum())
        oo_fmcsa = int(tables["fmcsa"]["owner_op_carriers"].sum())
        st.caption(
            f"Average employer trucking site shrank from **{c484.loc[2018, 'avg_size']:.1f}** to **{c484.loc[2025, 'avg_size']:.1f} workers**. "
            f"FMCSA census counts **{tot_fmcsa:,}** active for-hire carriers, **{oo_fmcsa:,}** (**{oo_fmcsa/tot_fmcsa*100:.1f}%**) single-truck owner-operators."
        )

    with f_right:
        st.markdown(f"**2. Highest Warehousable Tons per Payroll Dollar ({yr_end})**")
        pay_lev = metros_df[metros_df["avg_pay_end"] * metros_df["emp_end"] > 0].copy()
        pay_lev["tons_per_wage_dollar"] = (
            pay_lev["tons_k_end"] * 1000.0
        ) / (pay_lev["avg_pay_end"] * pay_lev["emp_end"])
        lev_top = pay_lev.nlargest(10, "tons_per_wage_dollar").sort_values("tons_per_wage_dollar")
        fig_lev = px.bar(
            lev_top,
            x="tons_per_wage_dollar",
            y="faf_name",
            orientation="h",
            color_discrete_sequence=[BLUE],
            text=lev_top["tons_per_wage_dollar"].map(lambda v: f"{v:.3f}"),
            labels={"tons_per_wage_dollar": f"{yr_end} Tons / Payroll Dollar ($)", "faf_name": ""},
        )
        fig_lev.update_traces(textposition="outside")
        fig_lev.update_layout(height=350, margin=dict(l=10, r=35, t=10, b=20))
        st.plotly_chart(fig_lev, width="stretch")

    st.markdown("---")
    st.markdown("**3. Illustrative 10-Year Leased Warehouse Economics (With Labor, CapEx & Ramp-Up)**")

    tight_wage_k = local_wage_k * (1.0 + wage_premium_pct / 100.0)
    short_npv_m, short_ebitda_m, short_be = compute_lease_npv(
        shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate
    )
    avoid_npv_m, avoid_ebitda_m, avoid_be = compute_lease_npv(
        avoid_util, avoid_disc, rev_per_sqft, lease_opex_sqft, headcount, local_wage_k, capex_m, ramp_months, discount_rate
    )
    spread_m = short_npv_m - avoid_npv_m

    if short_be >= 100.0:
        st.warning(
            f"At current inputs, total fixed lease + core payroll exceeds 100% capacity margin (break-even = {short_be:.1f}%)."
        )

    m1, m2, m3, m4 = st.columns(4)
    tight_payroll_m = headcount * tight_wage_k * (0.25 + 0.75 * shortlist_util / 90.0) / 1000.0
    m1.metric("Break-Even Utilization", f"{short_be:.1f}%", f"Scen A Payroll: ${tight_payroll_m:.2f}M/yr")
    m2.metric("Scenario A 10-Yr NPV (Tight)", f"${short_npv_m:+.2f}M", f"${short_ebitda_m:+.2f}M/yr EBITDA (+{wage_premium_pct}% wage)")
    m3.metric("Scenario B 10-Yr NPV (Oversupplied)", f"${avoid_npv_m:+.2f}M", f"${avoid_ebitda_m:+.2f}M/yr EBITDA (base wage)")
    m4.metric("Illustrative Scenario Spread", f"${spread_m:+.2f}M", "Single-facility difference")

    ec1, ec2 = st.columns(2)
    with ec1:
        npv_df = pd.DataFrame(
            {
                "Scenario": ["Scenario A (Tight Market)", "Scenario B (Oversupplied Market)"],
                "10-Year NPV ($M)": [short_npv_m, avoid_npv_m],
            }
        )
        fig_npv = px.bar(
            npv_df,
            x="Scenario",
            y="10-Year NPV ($M)",
            color="Scenario",
            color_discrete_map={
                "Scenario A (Tight Market)": GREEN,
                "Scenario B (Oversupplied Market)": RED,
            },
            text=npv_df["10-Year NPV ($M)"].map(lambda v: f"${v:+.2f}M"),
            title="10-Year After-CapEx NPV Comparison ($M)",
        )
        fig_npv.add_hline(y=0, line_color="black", line_width=1)
        fig_npv.update_traces(textposition="outside")
        fig_npv.update_layout(height=320, showlegend=False, margin=dict(l=10, r=10, t=40, b=20))
        st.plotly_chart(fig_npv, width="stretch")

    with ec2:
        # Tornado sensitivity (+/-20% around Scenario A tight-market assumptions)
        drivers = [
            ("Utilization (±10 pts)",
             compute_lease_npv(max(50, shortlist_util - 10), 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0],
             compute_lease_npv(min(100, shortlist_util + 10), 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0]),
            ("Revenue / sq ft (±20%)",
             compute_lease_npv(shortlist_util, 0.0, rev_per_sqft * 0.8, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0],
             compute_lease_npv(shortlist_util, 0.0, rev_per_sqft * 1.2, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0]),
            ("Rent & OpEx / sq ft (±20%)",
             compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft * 1.2, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0],
             compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft * 0.8, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0]),
            ("Annual Labor Payroll (±20%)",
             compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k * 1.2, capex_m, ramp_months, discount_rate)[0],
             compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k * 0.8, capex_m, ramp_months, discount_rate)[0]),
            ("Year-0 CapEx (±20%)",
             compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m * 1.2, ramp_months, discount_rate)[0],
             compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m * 0.8, ramp_months, discount_rate)[0]),
        ]
        torn_df = pd.DataFrame(drivers, columns=["Driver", "Downside NPV ($M)", "Upside NPV ($M)"])
        torn_df["Swing"] = (torn_df["Upside NPV ($M)"] - torn_df["Downside NPV ($M)"]).abs()
        torn_df = torn_df.sort_values("Swing", ascending=True)

        fig_torn = go.Figure()
        fig_torn.add_trace(
            go.Bar(
                y=torn_df["Driver"],
                x=torn_df["Downside NPV ($M)"] - short_npv_m,
                base=short_npv_m,
                orientation="h",
                name="Downside Case",
                marker_color=RED,
            )
        )
        fig_torn.add_trace(
            go.Bar(
                y=torn_df["Driver"],
                x=torn_df["Upside NPV ($M)"] - short_npv_m,
                base=short_npv_m,
                orientation="h",
                name="Upside Case",
                marker_color=GREEN,
            )
        )
        fig_torn.add_vline(x=short_npv_m, line_color="black", line_width=1.2)
        fig_torn.update_layout(
            barmode="overlay",
            title=f"Sensitivity Around Tight-Market Base (${short_npv_m:+.2f}M NPV)",
            xaxis_title="10-Year NPV ($M)",
            height=320,
            legend=dict(orientation="h", y=1.14),
            margin=dict(l=10, r=15, t=45, b=20),
        )
        st.plotly_chart(fig_torn, width="stretch")

    st.caption(
        "Illustrative sensitivity calculator only — public freight and BLS wage tables do not include local triple-net industrial rent or racking quotes."
    )
