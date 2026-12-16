"""
Warehouse site check — Interactive freight demand, labor capacity, and
lease economics explorer powered by Azure MySQL and Question/analytics_core.py.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from fpdf import FPDF

ROOT = Path(__file__).resolve().parent
QUESTION_DIR = ROOT / "Question"
if str(QUESTION_DIR) not in sys.path:
    sys.path.insert(0, str(QUESTION_DIR))

from analytics_core import compute_metro_panel, load_warehouse_tables  # noqa: E402

# ---------------------------------------------------------------------------
# 1. PAGE CONFIG
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Warehouse site check | Freight and labor explorer",
    page_icon=":material/local_shipping:",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# 2. CACHED DATA ACCESS & HELPERS
# ---------------------------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner="Loading live warehouse tables from Azure MySQL...")
def get_warehouse_data() -> dict:
    return load_warehouse_tables()


def inbound_mask(f: pd.DataFrame, interzone_only: bool, include_export: bool) -> pd.Series:
    if interzone_only:
        mask = ((f["flow_type"] == "domestic") & (f["is_interzone"] == 1)) | (f["flow_type"] == "import")
    else:
        mask = f["flow_type"].isin(["domestic", "import"])
    if include_export:
        mask = mask | (f["flow_type"] == "export_staging")
    return mask


def compute_lease_cashflows(
    util_pct: float,
    price_disc_pct: float,
    dc_sqft: float,
    rev_sqft: float,
    lease_sqft: float,
    workers: int,
    wage_k: float,
    init_capex_m: float,
    ramp_mo: int,
    wacc_pct: float,
) -> tuple[float, float, float, list[float]]:
    """Return (10-yr NPV $M, steady EBITDA $M/yr, breakeven util %, cumulative PV series Yr0..10)."""
    core_share = 0.25  # supervisors, maintenance: fixed
    annual_payroll = workers * (wage_k * 1000.0) * (core_share + (1.0 - core_share) * util_pct / 90.0)
    fixed_lease = dc_sqft * lease_sqft
    core_payroll = workers * (wage_k * 1000.0) * core_share
    var_payroll_at_100 = workers * (wage_k * 1000.0) * (1.0 - core_share) * (100.0 / 90.0)
    eff_rev_at_100 = dc_sqft * rev_sqft * (1.0 - price_disc_pct / 100.0)
    contrib_at_100 = eff_rev_at_100 - var_payroll_at_100
    breakeven_util = ((fixed_lease + core_payroll) / contrib_at_100 * 100.0) if contrib_at_100 > 0 else 999.0

    steady_rev = eff_rev_at_100 * (util_pct / 100.0)
    steady_ebitda = steady_rev - (fixed_lease + annual_payroll)
    avg_ramp_factor = ((12 - ramp_mo) * 1.0 + ramp_mo * 0.65) / 12.0 if ramp_mo > 0 else 1.0
    yr1_ebitda = steady_rev * avg_ramp_factor - (fixed_lease + annual_payroll)

    r = wacc_pct / 100.0
    cum_pv = [-init_capex_m]
    running = -init_capex_m * 1e6
    for t in range(1, 11):
        cf = yr1_ebitda if t == 1 else steady_ebitda
        running += cf / ((1.0 + r) ** t)
        cum_pv.append(round(running / 1e6, 2))
    return running / 1e6, steady_ebitda / 1e6, breakeven_util, cum_pv


def build_market_memo(
    row: pd.Series,
    cnty_sub: pd.DataFrame,
    yr_start: int,
    yr_end: int,
    warehousable_only: bool,
    modes_labels: list[str],
    us_gap_log: float,
) -> str:
    city = row["faf_name"]
    scope = "Warehousable cargo (excludes bulk)" if warehousable_only else "All FAF freight"
    lines = [
        f"# Warehouse site check - Market memo: {city}",
        "",
        f"- **Study window:** {yr_start}-{yr_end} | **Scope:** {scope} | **Modes:** {', '.join(modes_labels)}",
        f"- **Tier:** {row['tier']} (Volume rank #{int(row['tonnage_rank'])})",
        "",
        "## 1. Freight demand vs. local hiring",
        f"- **{yr_end} inbound volume:** {row['tons_k_end']/1000:,.1f}M tons ({row['rail_intermodal_share_pct']:.1f}% rail + intermodal)",
        f"- **Freight growth ({yr_start}-{yr_end}):** {row['tons_log_pct']:+.1f} log pts ({row['tons_growth_pct']:+.1f}% simple)",
        f"- **Logistics job growth ({yr_start}-{yr_end}):** {row['emp_log_pct']:+.1f} log pts ({row['emp_growth_pct']:+.1f}% simple)",
        f"- **Hiring vs. freight gap:** {row['gap_log_pts']:+.1f} log pts (U.S. average: {us_gap_log:+.1f} pts)",
        "",
        "## 2. Staffing and carrier capacity",
        f"- **Workload intensity:** {row['tons_per_worker_end']:,.0f} tons/worker ({row['tons_per_worker_chg_pct']:+.1f}% vs. {yr_start})",
        f"- **BLS real average pay change (CPI-U adjusted):** {row['real_pay_growth_pct']:+.1f}% ({yr_end} nominal avg pay: ${row['avg_pay_end']:,.0f}/yr)",
        f"- **Refrigerated warehousing (BLS NAICS 493120):** {row['cold_wh_emp']:,.0f} jobs ({int(row['cold_wh_rep_counties'])} of {int(row['zone_total_counties'])} counties reporting)",
        f"- **Technical & trade schools (NAICS 611519, includes CDL):** {row['trade_school_sites']:,.0f} sites",
        f"- **FMCSA active for-hire carriers:** {row['forhire_carriers']:,.0f} carriers ({row['owner_op_carriers']:,.0f} single-truck owner-operators)",
        f"- **Balanced-panel establishment coverage:** {row['coverage_pct']:.1f}%",
        "",
        "## 3. County footprint summary",
    ]
    if cnty_sub.empty:
        lines.append("- No balanced counties met criteria for this zone.")
    else:
        for _, cr in cnty_sub.sort_values("emp_end", ascending=False).head(10).iterrows():
            lines.append(
                f"- **{cr['area_title']} ({cr['area_fips']})**: {cr['emp_end']:,.0f} jobs "
                f"({cr['emp_log_chg']:+.1f} log pts), Avg pay ${cr['pay_end']:,.0f}, "
                f"{cr['forhire_carriers']:,.0f} for-hire FMCSA carriers"
            )
    lines += [
        "",
        "---",
        "*Source: Warehouse site check (BTS FAF5.7.1 + BLS QCEW + BLS CPI-U + DOT FMCSA Motor Carrier Census, Azure MySQL).*",
    ]
    return "\n".join(lines)


def build_market_memo_pdf(memo_md: str) -> bytes:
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


@st.dialog("Methodology and definitions", position="right", width="medium")
def show_methodology_dialog(us_stats: dict) -> None:
    st.markdown(
        "**Hiring vs. freight gap**\n\n"
        "Symmetric log change in warehousable inbound tonnage minus symmetric log change in "
        "private trucking + warehousing payroll employment (`ln(end / start) * 100`). "
        "Positive values mean cargo grew faster than local logistics hiring."
    )
    st.markdown(
        "**Inbound freight boundary**\n\n"
        "Follows `(flow_type = 'domestic' AND is_interzone = 1) OR flow_type = 'import'` across modes "
        "1 (Truck), 2 (Rail), and 5 (Intermodal), excluding bulk SCTG classes (gravel, sand, coal, crude, live animals). "
        "Foreign imports arriving in gateway ports such as Los Angeles, Northern NJ, and Houston remain included."
    )
    st.markdown(
        "**Balanced county panel & suppression**\n\n"
        "BLS QCEW confidentiality flags (`'N'`) are stored strictly as `NULL`, never `0`. "
        "Each metro's headline metrics aggregate only counties active at both endpoints (`<= 2` internal interpolated years) "
        "and require `>= 80%` baseline establishment coverage. Notice Connecticut is excluded for multi-year `2018-2024` runs "
        "because BLS switched CT counties to planning regions in 2024."
    )
    st.caption(
        f"Current window: {us_stats['start_yr']}-{us_stats['end_yr']} | CPI-U factor: {us_stats['cpi_ratio']:.3f}x | "
        f"Qualifying metros: {us_stats['metro_count']}"
    )


def card_header(title: str, caption: str | None = None, *, certified: bool = False):
    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(gap=None):
            badge = " :green-badge[:material/verified: Verified]" if certified else ""
            st.markdown(f"**{title}**{badge}")
            if caption:
                st.caption(caption)
        return st.container(horizontal=True, horizontal_alignment="right", width="content")


def short_label(name: str) -> str:
    return (
        name.replace(" MN-WI (MN Part)", "")
        .replace(" NY-NJ-CT-PA (NJ Part)", " (NJ)")
        .replace(" NY-NJ-CT-PA (NY Part)", " (NY)")
        .replace(" MA-RI-NH-CT (MA Part)", " (MA)")
        .replace(" IL-IN-WI (IL Part)", " (IL)")
        .replace(" TX-OK (TX Part)", "")
        .replace(" PA-NJ-DE-MD (PA Part)", " (PA)")
    )


# ---------------------------------------------------------------------------
# 3. LOAD LIVE WAREHOUSE TABLES
# ---------------------------------------------------------------------------
try:
    tables = get_warehouse_data()
except Exception as exc:
    st.error(f"Could not connect to Azure MySQL: {exc}", icon=":material/error:")
    st.info("Verify CrossWalk/db_config.env (or DATABASE_URL) is configured and reachable.")
    st.stop()


# ---------------------------------------------------------------------------
# 4. SESSION STATE DEFAULTS & RESET CALLBACK
# ---------------------------------------------------------------------------
DEFAULT_FILTER_STATE = {
    "yr_start": 2018,
    "yr_end": 2024,
    "warehousable_only": True,
    "interzone_only": True,
    "include_export": False,
    "selected_mode_labels": ["Truck (1)", "Rail (2)", "Intermodal (5)"],
    "industry_choice": "Trucking + Warehousing (484 + 493)",
    "top_n": 15,
    "shortlist_k": 5,
    "min_cov": 80,
}
for k, v in DEFAULT_FILTER_STATE.items():
    if k not in st.session_state:
        st.session_state[k] = v


def reset_filters() -> None:
    for k, v in DEFAULT_FILTER_STATE.items():
        st.session_state[k] = v


# ---------------------------------------------------------------------------
# 5. HEADER & TOP TOOLBAR (POPOVER FILTERS + DEFINITIONS DRAWER)
# ---------------------------------------------------------------------------
with st.container(horizontal=True, vertical_alignment="center"):
    with st.container(gap=None):
        st.title("Warehouse site check", icon=":material/warehouse:", anchor=False)
        st.caption("Demand vs. labor capacity, cargo engineering spec, and lease sensitivity across U.S. freight metros.")
    with st.container(horizontal=True, horizontal_alignment="right", width="content", vertical_alignment="center"):
        st.badge("Azure MySQL · 2018–2025", icon=":material/database:", color="orange")
        if st.button("Definitions", icon=":material/menu_book:", type="tertiary"):
            st.session_state["open_defs"] = True
        with st.popover("Methodology filters", icon=":material/tune:"):
            with st.container(horizontal=True):
                yr_start = st.selectbox("Start year", [2018, 2019, 2020, 2021, 2022, 2023], key="yr_start")
                yr_end = st.selectbox("End year", [2019, 2020, 2021, 2022, 2023, 2024], key="yr_end")
            if yr_start >= yr_end:
                st.warning("Start year must precede end year; using next valid year.")
                yr_end = min(2024, yr_start + 1)
            warehousable_only = st.checkbox(
                "Warehousable cargo only (excludes bulk)",
                key="warehousable_only",
            )
            interzone_only = st.checkbox(
                "Inter-zone domestic flows (all imports kept)",
                key="interzone_only",
            )
            include_export = st.checkbox(
                "Include export staging flows (trade_type = 3)",
                key="include_export",
            )
            mode_options = {
                "Truck (1)": "1",
                "Rail (2)": "2",
                "Intermodal (5)": "5",
            }
            selected_mode_labels = st.pills(
                "Transport modes (FAF5)",
                options=list(mode_options.keys()),
                selection_mode="multi",
                key="selected_mode_labels",
            )
            if not selected_mode_labels:
                selected_mode_labels = ["Truck (1)"]
            selected_modes = tuple(mode_options[m] for m in selected_mode_labels)

            industry_choice = st.selectbox(
                "Workforce scope (BLS QCEW)",
                [
                    "Trucking + Warehousing (484 + 493)",
                    "Trucking Only (NAICS 484)",
                    "Warehousing Only (NAICS 493)",
                ],
                key="industry_choice",
            )
            ind_map = {
                "Trucking + Warehousing (484 + 493)": ("484", "493"),
                "Trucking Only (NAICS 484)": ("484",),
                "Warehousing Only (NAICS 493)": ("493",),
            }
            selected_inds = ind_map[industry_choice]

            max_metros = int(tables["regions"]["is_metro"].sum())
            top_n = st.slider("Market scale cutoff (Top N metros)", 5, max_metros, key="top_n")
            shortlist_k = st.slider("Top-tier target count", 3, min(10, top_n), key="shortlist_k")
            min_cov = st.slider("Minimum county coverage (%)", 50, 95, step=5, key="min_cov")
            st.button("Reset defaults", icon=":material/restart_alt:", on_click=reset_filters, width="stretch")

# Read state values cleanly
yr_start = int(st.session_state["yr_start"])
yr_end = int(st.session_state["yr_end"])
if yr_start >= yr_end:
    yr_end = min(2024, yr_start + 1)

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

if st.session_state.pop("open_defs", False):
    show_methodology_dialog(us_stats)

# Sync interactive selection cleanly across pills, dropdown, and clickable ECharts
market_choices = top_n_df["faf_name"].tolist() + [
    n for n in metros_df.sort_values("tons_k_end", ascending=False)["faf_name"].tolist()
    if n not in set(top_n_df["faf_name"])
]
if not market_choices:
    st.warning("No qualifying metros match the current filter combination. Widen your filters.")
    st.stop()

if "focus_market" not in st.session_state or st.session_state["focus_market"] not in market_choices:
    st.session_state["focus_market"] = market_choices[0]


# Handle click selections from any ECharts widget prior to drawing Focus card
def _sync_from_chart_click(event_key: str, source_df: pd.DataFrame) -> None:
    ev = st.session_state.get(event_key)
    if ev and getattr(ev, "selection", None) and ev.selection.selected:
        for grp in ev.selection.selected:
            if grp.get("data_indices"):
                idx = grp["data_indices"][0]
                tier_name = grp.get("series_name")
                sub = source_df[source_df["tier"] == tier_name] if tier_name in set(source_df["tier"]) else source_df
                if 0 <= idx < len(sub):
                    picked = str(sub.iloc[idx]["faf_name"])
                    marker = f"{event_key}:{picked}"
                    if st.session_state.get("_last_chart_pick") != marker and picked in market_choices:
                        st.session_state["_last_chart_pick"] = marker
                        st.session_state["focus_market"] = picked
                        break


# ---------------------------------------------------------------------------
# 6. SIDEBAR: FOCUS MARKET & LEASE SIMULATOR CONTROLS
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Site and lease controls", icon=":material/sliders:")
    selected_market = st.selectbox(
        "Focus market (updates brief, counties, and memo)",
        options=market_choices,
        key="focus_market",
    )
    compare_options = ["None"] + [m for m in market_choices if m != selected_market]
    compare_market = st.selectbox(
        "Compare side-by-side with",
        options=compare_options,
        index=1 if len(compare_options) > 1 else 0,
        key="compare_market",
    )

    focus_row = metros_df[metros_df["faf_name"] == selected_market].iloc[0]
    default_wage = float(round(focus_row["avg_pay_end"] / 1000.0, 1)) if pd.notna(focus_row["avg_pay_end"]) else 60.0

    st.header("Lease economics simulator", icon=":material/calculate:")
    st.caption("Edit rent, staffing, and utilization assumptions below (no rent data lives in federal tables).")
    dc_sqft = st.slider("Warehouse size (sq ft)", 100_000, 600_000, 250_000, 25_000)
    rev_per_sqft = st.slider("Revenue at 100% capacity ($/sq ft/yr)", 12.0, 28.0, 19.0, 0.5)
    lease_opex_sqft = st.slider("Rent + fixed OpEx excl. labor ($/sq ft/yr)", 6.0, 16.0, 9.8, 0.2)
    headcount = st.slider(
        "Staff needed at 90% utilization (headcount)",
        30,
        250,
        85,
        5,
        help="Staff needed at 90% utilization (25% core fixed + 75% scales with volume).",
    )
    local_wage_k = st.slider(
        "Annual loaded pay per worker ($K/yr)",
        40.0,
        110.0,
        min(110.0, max(40.0, round(default_wage * 1.15, 1))),
        1.0,
        help="Defaults to ~1.15x Focus market BLS average pay.",
    )
    wage_premium_pct = st.slider("Tight-market wage premium (%)", 0, 12, 6, 1)
    capex_m = st.slider("Year-0 racking & fit-out CapEx ($M)", 0.5, 8.0, 2.5, 0.25)
    ramp_months = st.slider("Year-1 ramp-up period (months)", 0, 12, 6, 1)
    shortlist_util = st.slider("Scenario A utilization (%)", 70, 98, 90, 1)
    avoid_util = st.slider("Scenario B utilization (%)", 50, 88, 72, 1)
    avoid_disc = st.slider("Oversupplied rate discount (%)", 0, 15, 6, 1)
    discount_rate = st.slider("Discount rate / WACC (%)", 5.0, 12.0, 8.0, 0.5)
    st.caption("Scenario A and B utilization values are editable user assumptions, not derived from data.")


# ---------------------------------------------------------------------------
# 7. NATIONAL BENCHMARK KPI ROW (WITH TREND SPARKLINES)
# ---------------------------------------------------------------------------
_faf_all = tables["faf"]
_f_trend = _faf_all[
    inbound_mask(_faf_all, interzone_only, include_export) & _faf_all["dms_mode"].isin(selected_modes)
].merge(tables["sctg"][["sctg2", "storage_class"]], on="sctg2", how="left")
if warehousable_only:
    _f_trend = _f_trend[_f_trend["storage_class"] != "Bulk (non-warehouse)"]
_tons_series = _f_trend[_f_trend["year"].between(yr_start, yr_end)].groupby("year")["tons_thousand"].sum().sort_index()
_tons_spark = [round(float(v / _tons_series.iloc[0] * 100.0), 1) for v in _tons_series] if not _tons_series.empty else None

_q_trend = tables["qcew"][
    (tables["qcew"]["industry_code"].isin(selected_inds))
    & (tables["qcew"]["is_bal_2024"] == 1)
    & (tables["qcew"]["year"].between(yr_start, yr_end))
]
_emp_series = _q_trend.groupby("year")["emp_bal_2024"].sum().sort_index()
_emp_spark = [round(float(v / _emp_series.iloc[0] * 100.0), 1) for v in _emp_series] if not _emp_series.empty else None

displayed_n = len(top_n_df)
top_leader = top_n_df[top_n_df["is_shortlist"]].iloc[0] if not top_n_df[top_n_df["is_shortlist"]].empty else top_n_df.iloc[0]

with st.container(horizontal=True):
    st.metric(
        f"U.S. inbound freight ({yr_start}–{yr_end})",
        f"{us_stats['us_tons_log']:+.1f} log pts",
        f"{us_stats['us_tons_pct']:+.1f}%",
        delta_description="simple volume change",
        border=True,
        chart_data=_tons_spark,
        chart_type="area",
        help="Domestic inter-zone flows + arriving foreign imports (bulk excluded when enabled).",
    )
    st.metric(
        "U.S. logistics hiring",
        f"{us_stats['us_emp_log']:+.1f} log pts",
        f"{us_stats['us_emp_pct']:+.1f}%",
        delta_color="inverse",
        delta_description="headcount growth",
        border=True,
        chart_data=_emp_spark,
        chart_type="line",
        help=f"Balanced county payroll employment ({industry_choice}).",
    )
    st.metric(
        "U.S. hiring vs. freight gap",
        f"{us_stats['us_gap_log']:+.1f} pts",
        f"{us_stats['metro_count']} metros",
        delta_color="off",
        delta_description="qualifying >=80% cov.",
        border=True,
        help="Freight log growth minus hiring log growth.",
    )
    st.metric(
        f"Top {displayed_n} volume share",
        f"{us_stats['top_n_share']:.1f}%",
        f"{top_n_df['tons_k_end'].min()/1000:.1f}M min",
        delta_color="off",
        delta_description="smallest hub in slice",
        border=True,
    )
    st.metric(
        "Closest to freight",
        short_label(top_leader["faf_name"]),
        f"{top_leader['gap_log_pts']:+.1f} pts",
        delta_description="leader gap index",
        border=True,
    )


# ---------------------------------------------------------------------------
# 8. EDITORIAL EXECUTIVE BRIEF CARD & TOP-TIER QUICK PILLS
# ---------------------------------------------------------------------------
top_tier_df = top_n_df[top_n_df["gap_log_pts"] >= us_stats["us_gap_log"]].head(6)
pill_options = top_tier_df["faf_name"].tolist()


def _on_pill_pick() -> None:
    picked = st.session_state.get("tier_pill")
    if picked and picked in market_choices:
        st.session_state["focus_market"] = picked


focus_cnty = cnty_df[cnty_df["faf_zone"] == focus_row["faf_zone"]].merge(
    tables["counties"][["area_fips", "area_title", "state_name"]],
    on="area_fips",
    how="left",
)
memo_md = build_market_memo(
    focus_row, focus_cnty, yr_start, yr_end, warehousable_only, selected_mode_labels, us_stats["us_gap_log"]
)
memo_pdf = build_market_memo_pdf(memo_md)
safe_slug = short_label(focus_row["faf_name"]).replace(" ", "_").replace("(", "").replace(")", "")

with st.container(border=True):
    hdr_right = card_header(
        f"Active brief: {focus_row['faf_name']}",
        f"Rank #{int(focus_row['tonnage_rank'])} by {yr_end} inbound volume · {focus_row['tier']} · Click any chart bar or top-tier pill below to inspect.",
        certified=True,
    )
    with hdr_right:
        st.download_button(
            "PDF memo",
            data=memo_pdf,
            file_name=f"market_memo_{safe_slug}_{yr_start}_{yr_end}.pdf",
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
        )
        st.download_button(
            "Markdown",
            data=memo_md,
            file_name=f"market_memo_{safe_slug}_{yr_start}_{yr_end}.md",
            mime="text/markdown",
            icon=":material/description:",
        )

    b_col1, b_col2 = st.columns([1.45, 1.0], vertical_alignment="center")
    with b_col1:
        st.markdown(
            f"**{short_label(focus_row['faf_name'])}** moved **{focus_row['tons_k_end']/1000:.1f}M tons** "
            f"(**{focus_row['rail_intermodal_share_pct']:.1f}%** rail + intermodal) with a Hiring vs. Freight Gap of "
            f"**`{focus_row['gap_log_pts']:+.1f}` log pts** vs. the **`{us_stats['us_gap_log']:+.1f}`** U.S. benchmark. "
            f"Real pay moved **`{focus_row['real_pay_growth_pct']:+.1f}%`** ({yr_end} nominal avg **`${focus_row['avg_pay_end']:,.0f}`**); "
            f"FMCSA lists **`{focus_row['forhire_carriers']:,.0f}`** active for-hire carriers and **`{int(focus_row['cold_wh_emp']):,}`** "
            f"refrigerated-warehousing jobs (**{int(focus_row['cold_wh_rep_counties'])} of {int(focus_row['zone_total_counties'])}** counties reporting)."
        )
    with b_col2:
        if pill_options:
            st.session_state["tier_pill"] = selected_market if selected_market in pill_options else None
            st.pills(
                "Quick-jump top tier (unranked)",
                options=pill_options,
                format_func=short_label,
                key="tier_pill",
                on_change=_on_pill_pick,
            )


# ---------------------------------------------------------------------------
# 9. FOUR CLEAN DECISION TABS
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs([
    "Which markets?",
    "Can you staff it?",
    "What should you build?",
    "Drivers and economics",
])

TIER_COLORS = {
    "Closest to freight (Shortlist)": "#1B7837",
    "Above U.S. benchmark (Selective)": "#008A7B",
    "Hiring far ahead of freight": "#B91C1C",
    "Small hubs where freight grew faster": "#0369A1",
    "Other U.S. metros": "#94A3B8",
}


# === TAB 1: WHICH MARKETS? ===
with tab1:
    c_left, c_right = st.columns([1.0, 1.2])

    bar_src = top_n_df.sort_values("gap_log_pts", ascending=True).copy()
    bar_src["short_name"] = bar_src["faf_name"].map(short_label)
    bar_src["gap_round"] = bar_src["gap_log_pts"].round(1)
    bar_src["tons_m"] = (bar_src["tons_k_end"] / 1000.0).round(1)
    bar_src["tons_log_r"] = bar_src["tons_log_pct"].round(1)
    bar_src["emp_log_r"] = bar_src["emp_log_pct"].round(1)
    bar_tiers = [t for t in TIER_COLORS if t in set(bar_src["tier"])]

    with c_left:
        with st.container(border=True):
            card_header(
                f"Top {displayed_n} markets ranked by gap",
                "Click any bar to inspect that metro across all tabs.",
            )
            bar_datasets = [{"source": bar_src[["faf_name", "short_name", "gap_round", "tier", "tons_m", "tons_log_r", "emp_log_r"]]}]
            bar_series = []
            for idx_t, t_name in enumerate(bar_tiers, start=1):
                bar_datasets.append({"transform": {"type": "filter", "config": {"dimension": "tier", "=": t_name}}})
                bar_series.append({
                    "type": "bar",
                    "name": t_name,
                    "datasetIndex": idx_t,
                    "stack": "gap",
                    "selectedMode": "single",
                    "itemStyle": {"color": TIER_COLORS[t_name]},
                    "encode": {
                        "x": "gap_round",
                        "y": "short_name",
                        "tooltip": ["faf_name", "gap_round", "tons_m", "tons_log_r", "emp_log_r"],
                    },
                    "label": {"show": True, "position": "left", "formatter": "{@gap_round}"},
                })
            if bar_series:
                bar_series[0]["markLine"] = {
                    "symbol": "none",
                    "data": [
                        {"xAxis": round(us_stats["us_gap_log"], 1), "label": {"formatter": f"U.S. avg {us_stats['us_gap_log']:.1f}"}},
                        {"xAxis": 0, "lineStyle": {"type": "solid"}},
                    ],
                }
            bar_h = max(430, min(1400, displayed_n * 28 + 80))
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item"},
                    "legend": {"top": 0, "type": "scroll"},
                    "grid": {"left": "30%", "right": "8%", "top": 42, "bottom": 32},
                    "dataset": bar_datasets,
                    "xAxis": {"type": "value", "name": "Gap (log pts)", "nameLocation": "middle", "nameGap": 22},
                    "yAxis": {"type": "category"},
                    "series": bar_series,
                },
                height=bar_h,
                key="rank_bar_chart",
                on_select="rerun",
                alt=f"Horizontal bar chart ranking the Top {displayed_n} freight hubs by Hiring vs. Freight Gap against the {us_stats['us_gap_log']:.1f} U.S. average.",
            )
            _sync_from_chart_click("rank_bar_chart", bar_src)

    scat_src = metros_df.copy()
    scat_src["short_name"] = scat_src["faf_name"].map(short_label)
    scat_src["emp_log_r"] = scat_src["emp_log_pct"].round(1)
    scat_src["tons_log_r"] = scat_src["tons_log_pct"].round(1)
    scat_src["gap_round"] = scat_src["gap_log_pts"].round(1)
    scat_src["tons_m"] = (scat_src["tons_k_end"] / 1000.0).round(1)
    scat_tiers = [t for t in TIER_COLORS if t in set(scat_src["tier"])]

    with c_right:
        with st.container(border=True):
            card_header(
                f"Hiring vs. freight growth across {len(scat_src)} metros",
                "Bubble area reflects inbound tons; dashed diagonal shows 1:1 parity.",
            )
            scat_datasets = [{"source": scat_src[["faf_name", "short_name", "emp_log_r", "tons_log_r", "gap_round", "tons_m", "tier"]]}]
            scat_series = []
            for idx_t, t_name in enumerate(scat_tiers, start=1):
                scat_datasets.append({"transform": {"type": "filter", "config": {"dimension": "tier", "=": t_name}}})
                scat_series.append({
                    "type": "scatter",
                    "name": t_name,
                    "datasetIndex": idx_t,
                    "selectedMode": "single",
                    "itemStyle": {"color": TIER_COLORS[t_name], "opacity": 0.85},
                    "encode": {
                        "x": "emp_log_r",
                        "y": "tons_log_r",
                        "tooltip": ["faf_name", "tons_m", "tons_log_r", "emp_log_r", "gap_round"],
                    },
                })
            # Overlay 1:1 parity reference line
            p_lo = round(min(-25.0, float(scat_src["emp_log_r"].min()) - 3.0), 1)
            p_hi = round(max(25.0, float(scat_src["tons_log_r"].max()) + 4.0), 1)
            scat_series.append({
                "type": "line",
                "name": "1:1 parity (freight = hiring)",
                "showSymbol": False,
                "lineStyle": {"type": "dashed", "width": 1.4},
                "data": [[p_lo, p_lo], [p_hi, p_hi]],
                "silent": True,
            })
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item"},
                    "legend": {"top": 0, "type": "scroll"},
                    "grid": {"left": "10%", "right": "6%", "top": 46, "bottom": 42},
                    "dataset": scat_datasets,
                    "visualMap": [{
                        "show": False,
                        "dimension": "tons_m",
                        "min": float(scat_src["tons_m"].min()),
                        "max": max(1.0, float(scat_src["tons_m"].max())),
                        "inRange": {"symbolSize": [8, 34]},
                    }],
                    "xAxis": {"type": "value", "name": f"Logistics job growth ({yr_start}–{yr_end}, log %)", "nameLocation": "middle", "nameGap": 26},
                    "yAxis": {"type": "value", "name": "Inbound freight (log %)"},
                    "series": scat_series,
                },
                height=max(430, min(560, bar_h)),
                key="parity_scatter_chart",
                on_select="rerun",
                alt=f"Scatter plot comparing freight growth to logistics hiring across {len(scat_src)} qualifying U.S. metros against the 1:1 parity line.",
            )
            _sync_from_chart_click("parity_scatter_chart", scat_src)

    # Head-to-Head Market Comparison (if user picks a second market) + Cutoff Sensitivity
    if compare_market != "None" and compare_market in set(metros_df["faf_name"]):
        comp_row = metros_df[metros_df["faf_name"] == compare_market].iloc[0]
        with st.container(border=True):
            card_header(
                f"Side-by-side comparison: {short_label(selected_market)} vs. {short_label(compare_market)}",
                "Compare any two qualifying markets across volume, labor tightness, and carrier supply.",
            )
            cmp_tbl = pd.DataFrame({
                "Metric": [
                    f"{yr_end} inbound volume (M tons)",
                    "Rail + intermodal share (%)",
                    f"Freight growth ({yr_start}–{yr_end}, log pts)",
                    f"Hiring growth ({yr_start}–{yr_end}, log pts)",
                    "Hiring vs. freight gap (log pts)",
                    f"Real average pay change ({yr_start}–{yr_end})",
                    f"{yr_end} nominal avg annual pay",
                    "Refrigerated warehouse jobs (493120)",
                    "FMCSA active for-hire carriers",
                    "Technical & trade schools (NAICS 611519)",
                ],
                short_label(selected_market): [
                    f"{focus_row['tons_k_end']/1000:.1f}M (#{int(focus_row['tonnage_rank'])})",
                    f"{focus_row['rail_intermodal_share_pct']:.1f}%",
                    f"{focus_row['tons_log_pct']:+.1f}",
                    f"{focus_row['emp_log_pct']:+.1f}",
                    f"{focus_row['gap_log_pts']:+.1f}",
                    f"{focus_row['real_pay_growth_pct']:+.1f}%",
                    f"${focus_row['avg_pay_end']:,.0f}",
                    f"{int(focus_row['cold_wh_emp']):,} ({int(focus_row['cold_wh_rep_counties'])}/{int(focus_row['zone_total_counties'])} cntys)",
                    f"{int(focus_row['forhire_carriers']):,}",
                    f"{int(focus_row['trade_school_sites']):,}",
                ],
                short_label(compare_market): [
                    f"{comp_row['tons_k_end']/1000:.1f}M (#{int(comp_row['tonnage_rank'])})",
                    f"{comp_row['rail_intermodal_share_pct']:.1f}%",
                    f"{comp_row['tons_log_pct']:+.1f}",
                    f"{comp_row['emp_log_pct']:+.1f}",
                    f"{comp_row['gap_log_pts']:+.1f}",
                    f"{comp_row['real_pay_growth_pct']:+.1f}%",
                    f"${comp_row['avg_pay_end']:,.0f}",
                    f"{int(comp_row['cold_wh_emp']):,} ({int(comp_row['cold_wh_rep_counties'])}/{int(comp_row['zone_total_counties'])} cntys)",
                    f"{int(comp_row['forhire_carriers']):,}",
                    f"{int(comp_row['trade_school_sites']):,}",
                ],
            })
            st.dataframe(
                cmp_tbl,
                hide_index=True,
                width="stretch",
                alt=f"Side-by-side comparison of {short_label(selected_market)} and {short_label(compare_market)} metrics.",
            )

    with st.container(border=True):
        card_header(
            "Cutoff sensitivity check (Top 10 vs. Top 15 vs. Top 20)",
            "Verifies whether top-tier membership changes with metro scale cutoffs.",
        )
        sens_rows = []
        tot_tons = metros_df["tons_k_end"].sum()
        for n_cut in (10, 15, 20):
            sub_c = metros_df[metros_df["tonnage_rank"] <= n_cut]
            leaders = (
                sub_c[sub_c["gap_log_pts"] >= us_stats["us_gap_log"]]
                .sort_values("gap_log_pts", ascending=False)
                .head(shortlist_k)
            )
            sens_rows.append({
                "Cutoff": f"Top {n_cut}" + (" (current)" if n_cut == top_n else ""),
                "Metro volume share": f"{sub_c['tons_k_end'].sum() / tot_tons * 100:.1f}%" if tot_tons else "0%",
                "Smallest metro included": f"{sub_c['tons_k_end'].min()/1000:.1f}M tons" if not sub_c.empty else "N/A",
                f"Leaders beating U.S. avg (<= {shortlist_k})": ", ".join(
                    f"{short_label(r['faf_name'])} ({r['gap_log_pts']:+.1f})" for _, r in leaders.iterrows()
                ),
            })
        st.dataframe(
            pd.DataFrame(sens_rows),
            width="stretch",
            hide_index=True,
            alt="Sensitivity table comparing Top 10, Top 15, and Top 20 metro volume cutoffs.",
        )


# === TAB 2: CAN YOU STAFF IT? ===
with tab2:
    t_left, t_right = st.columns([1.05, 1.0])
    tight_df = top_n_df.copy()
    tight_df["short_name"] = tight_df["faf_name"].map(short_label)
    tight_df["tpw_chg_r"] = tight_df["tons_per_worker_chg_pct"].round(1)
    tight_df["pay_chg_r"] = tight_df["real_pay_growth_pct"].round(1)
    tight_tiers = [t for t in TIER_COLORS if t in set(tight_df["tier"])]

    with t_left:
        with st.container(border=True):
            card_header(
                f"Workload change vs. real wage growth ({yr_start}–{yr_end})",
                f"CPI-U factor {us_stats['cpi_ratio']:.3f}x · Top-right quadrant indicates tightest labor competition.",
            )
            t_datasets = [{"source": tight_df[["faf_name", "short_name", "tpw_chg_r", "pay_chg_r", "tier", "trade_school_sites"]]}]
            t_series = []
            for idx_t, t_name in enumerate(tight_tiers, start=1):
                t_datasets.append({"transform": {"type": "filter", "config": {"dimension": "tier", "=": t_name}}})
                t_series.append({
                    "type": "scatter",
                    "name": t_name,
                    "datasetIndex": idx_t,
                    "selectedMode": "single",
                    "symbolSize": 14,
                    "itemStyle": {"color": TIER_COLORS[t_name]},
                    "encode": {
                        "x": "tpw_chg_r",
                        "y": "pay_chg_r",
                        "tooltip": ["faf_name", "tpw_chg_r", "pay_chg_r", "trade_school_sites"],
                    },
                })
            if t_series:
                t_series[0]["markLine"] = {
                    "symbol": "none",
                    "data": [
                        {"xAxis": round(us_stats["us_tpw_chg"], 1), "label": {"formatter": f"U.S. load {us_stats['us_tpw_chg']:.1f}%"}},
                        {"yAxis": round(us_stats["us_real_pay_chg"], 1), "label": {"formatter": f"U.S. pay {us_stats['us_real_pay_chg']:.1f}%"}},
                    ],
                }
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item"},
                    "legend": {"top": 0, "type": "scroll"},
                    "grid": {"left": "12%", "right": "8%", "top": 46, "bottom": 42},
                    "dataset": t_datasets,
                    "xAxis": {"type": "value", "name": "Tons per worker change (%)", "nameLocation": "middle", "nameGap": 26},
                    "yAxis": {"type": "value", "name": "Real pay change (%)"},
                    "series": t_series,
                },
                height=440,
                key="tightness_scatter_chart",
                on_select="rerun",
                alt=f"Scatter plot comparing workload-per-worker changes to CPI-adjusted real wage growth across Top {displayed_n} markets.",
            )
            _sync_from_chart_click("tightness_scatter_chart", tight_df)

    with t_right:
        with st.container(border=True):
            card_header("Workforce, pay, and carrier supply", "CPI-U real pay, technical/trade schools (NAICS 611519), and FMCSA for-hire carriers.")
            disp_t = top_n_df[
                [
                    "short_name" if "short_name" in top_n_df.columns else "faf_name",
                    "avg_pay_end",
                    "real_pay_growth_pct",
                    "tons_per_worker_chg_pct",
                    "trade_school_sites",
                    "forhire_carriers",
                    "owner_op_carriers",
                ]
            ].copy()
            disp_t["faf_name"] = disp_t.iloc[:, 0].map(short_label)
            st.dataframe(
                disp_t,
                column_config={
                    "faf_name": st.column_config.TextColumn("Market"),
                    "avg_pay_end": st.column_config.NumberColumn(f"{yr_end} avg pay", format="$%,.0f"),
                    "real_pay_growth_pct": st.column_config.NumberColumn("Real pay chg", format="%+.1f%%"),
                    "tons_per_worker_chg_pct": st.column_config.NumberColumn("Load/worker", format="%+.1f%%"),
                    "trade_school_sites": st.column_config.NumberColumn("Tech & trade schools (CDL incl.)", format="%,.0f"),
                    "forhire_carriers": st.column_config.NumberColumn("FMCSA for-hire", format="%,.0f"),
                    "owner_op_carriers": st.column_config.NumberColumn("Owner-ops", format="%,.0f"),
                },
                height=440,
                width="stretch",
                hide_index=True,
                alt=f"Staffing and FMCSA carrier summary table for Top {displayed_n} freight markets.",
            )

    # County drill-down card
    with st.container(border=True):
        card_header(
            f"County breakdown inside {selected_market}",
            "Evaluate county wage differences, hiring pace, and for-hire owner-operator density before shortlisting industrial submarkets.",
        )
        c_sub = focus_cnty.sort_values("emp_end", ascending=False).copy()
        c_sub["county_label"] = c_sub["area_title"].fillna(c_sub["area_fips"])
        c_sub["owner_op_pct"] = np.where(
            c_sub["forhire_carriers"] > 0,
            c_sub["owner_op_carriers"] / c_sub["forhire_carriers"] * 100.0,
            0.0,
        )
        c_sub["emp_log_r"] = c_sub["emp_log_chg"].round(1)
        c_sub["pay_end_r"] = c_sub["pay_end"].round(0)

        cd1, cd2 = st.columns([1.0, 1.2])
        with cd1:
            if c_sub.empty:
                st.caption("No balanced counties met the active coverage filters in this zone.")
            else:
                st.echarts_chart(
                    {
                        "tooltip": {"trigger": "item"},
                        "grid": {"left": "14%", "right": "6%", "top": 24, "bottom": 42},
                        "dataset": {"source": c_sub[["county_label", "emp_log_r", "pay_end_r", "emp_end", "forhire_carriers", "owner_op_pct"]].round(1)},
                        "visualMap": [{
                            "show": False,
                            "dimension": "emp_end",
                            "min": float(c_sub["emp_end"].min()),
                            "max": max(1.0, float(c_sub["emp_end"].max())),
                            "inRange": {"symbolSize": [10, 34]},
                        }],
                        "xAxis": {"type": "value", "name": f"County job growth ({yr_start}–{yr_end}, log %)", "nameLocation": "middle", "nameGap": 26},
                        "yAxis": {"type": "value", "name": f"{yr_end} avg pay ($)"},
                        "series": [{
                            "type": "scatter",
                            "name": "County",
                            "encode": {
                                "x": "emp_log_r",
                                "y": "pay_end_r",
                                "tooltip": ["county_label", "emp_end", "pay_end_r", "emp_log_r", "forhire_carriers", "owner_op_pct"],
                            },
                        }],
                    },
                    height=350,
                    alt=f"County-level scatter of logistics pay versus hiring growth inside {selected_market}.",
                )
        with cd2:
            c_disp = c_sub[
                [
                    "county_label", "emp_end", "emp_log_chg", "pay_end",
                    "real_pay_chg_pct", "forhire_carriers", "owner_op_pct", "new_carriers_2024",
                ]
            ].copy()
            st.dataframe(
                c_disp,
                column_config={
                    "county_label": st.column_config.TextColumn("County"),
                    "emp_end": st.column_config.NumberColumn(f"{yr_end} jobs", format="%,.0f"),
                    "emp_log_chg": st.column_config.NumberColumn("Jobs chg (log)", format="%+.1f%%"),
                    "pay_end": st.column_config.NumberColumn("Avg pay", format="$%,.0f"),
                    "real_pay_chg_pct": st.column_config.NumberColumn("Real pay chg", format="%+.1f%%"),
                    "forhire_carriers": st.column_config.NumberColumn("For-hire carriers", format="%,.0f"),
                    "owner_op_pct": st.column_config.ProgressColumn("Owner-op %", min_value=0, max_value=100, format="%.1f%%"),
                    "new_carriers_2024": st.column_config.NumberColumn("2024 entrants", format="%,.0f"),
                },
                height=350,
                width="stretch",
                hide_index=True,
                alt=f"County table inside {selected_market} detailing jobs, pay, and FMCSA carriers.",
            )


# === TAB 3: WHAT SHOULD YOU BUILD? ===
with tab3:
    faf_raw = tables["faf"]
    faf_sub = faf_raw[
        (faf_raw["year"] == yr_end)
        & (faf_raw["is_preliminary"] == 0)
        & (faf_raw["dms_mode"].isin(selected_modes))
    ].copy()
    faf_mix = faf_sub[inbound_mask(faf_sub, interzone_only, include_export)].merge(
        tables["sctg"], on="sctg2"
    ).merge(
        top_n_df[
            [
                "faf_zone", "faf_name", "gap_log_pts", "is_shortlist",
                "cold_wh_emp", "cold_wh_rep_counties", "zone_total_counties",
                "rail_intermodal_share_pct",
            ]
        ],
        on="faf_zone",
    )

    c_mix, c_drill = st.columns([1.2, 1.0])
    with c_mix:
        with st.container(border=True):
            hdr_mix = card_header(f"Facility engineering spec by inbound cargo mix ({yr_end})", "Separates perishable cold-chain (SCTG 03, 05) from mixed food (07), secure/high-value, and dry storage.")
            inc_bulk = hdr_mix.toggle("Include bulk freight", value=False, key="inc_bulk_toggle")
            mix_work = faf_mix if inc_bulk else faf_mix[faf_mix["storage_class"] != "Bulk (non-warehouse)"]
            classes_order = [
                "Cold-chain (perishable)",
                "Food & beverage (mixed/dry)",
                "Secure / high-value",
                "General dry",
            ] + (["Bulk (non-warehouse)"] if inc_bulk else [])

            ordered_names = top_n_df.sort_values("gap_log_pts", ascending=False)["faf_name"].tolist()
            mix_tbl = (
                mix_work.pivot_table(index="faf_name", columns="storage_class", values="tons_thousand", aggfunc="sum", fill_value=0.0)
                .reindex(index=ordered_names, columns=classes_order, fill_value=0.0)
            )
            mix_pct = (mix_tbl.div(mix_tbl.sum(axis=1), axis=0) * 100.0).fillna(0.0).round(1)
            mix_pct_plot = mix_pct.iloc[::-1].reset_index()
            mix_pct_plot["short_name"] = mix_pct_plot["faf_name"].map(short_label)

            class_colors = {
                "Cold-chain (perishable)": "#0369A1",
                "Food & beverage (mixed/dry)": "#38BDF8",
                "Secure / high-value": "#B91C1C",
                "General dry": "#D97706",
                "Bulk (non-warehouse)": "#64748B",
            }
            mix_series = [
                {
                    "type": "bar",
                    "name": cls,
                    "stack": "total",
                    "itemStyle": {"color": class_colors[cls]},
                    "encode": {"x": cls, "y": "short_name"},
                }
                for cls in classes_order
            ]
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "legend": {"top": 0, "type": "scroll"},
                    "grid": {"left": "28%", "right": "5%", "top": 42, "bottom": 32},
                    "dataset": {"source": mix_pct_plot},
                    "xAxis": {"type": "value", "min": 0, "max": 100, "name": "Share (%)", "nameLocation": "middle", "nameGap": 22},
                    "yAxis": {"type": "category"},
                    "series": mix_series,
                },
                height=max(440, displayed_n * 27 + 60),
                alt=f"100% stacked horizontal bar chart showing perishable, mixed food, high-value, and dry storage shares across Top {displayed_n} markets.",
            )

    with c_drill:
        with st.container(border=True):
            ordered_names = top_n_df.sort_values("gap_log_pts", ascending=False)["faf_name"].tolist()
            drill_idx = ordered_names.index(selected_market) if selected_market in ordered_names else 0
            drill_metro = st.selectbox("Inspect top commodities in market", ordered_names, index=drill_idx)
            d_meta = top_n_df[top_n_df["faf_name"] == drill_metro].iloc[0]

            with st.container(horizontal=True):
                st.metric("Rail + intermodal share", f"{d_meta['rail_intermodal_share_pct']:.1f}%", border=True)
                st.metric(
                    "Cold storage jobs (493120)",
                    f"{d_meta['cold_wh_emp']:,.0f}",
                    f"{int(d_meta['cold_wh_rep_counties'])} of {int(d_meta['zone_total_counties'])} counties",
                    delta_color="off",
                    delta_description="reporting disclosed data",
                    border=True,
                )

            drill_df = (
                mix_work[mix_work["faf_name"] == drill_metro]
                .groupby(["commodity_title", "storage_class"], as_index=False)["tons_thousand"]
                .sum()
                .nlargest(8, "tons_thousand")
                .sort_values("tons_thousand", ascending=True)
            )
            drill_df["tons_m"] = (drill_df["tons_thousand"] / 1000.0).round(2)
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "grid": {"left": "40%", "right": "8%", "top": 18, "bottom": 36},
                    "dataset": {"source": drill_df[["commodity_title", "tons_m", "storage_class"]]},
                    "xAxis": {"type": "value", "name": f"{yr_end} inbound tons (M)", "nameLocation": "middle", "nameGap": 22},
                    "yAxis": {"type": "category"},
                    "series": [{
                        "type": "bar",
                        "name": "Inbound tons (M)",
                        "encode": {"x": "tons_m", "y": "commodity_title", "tooltip": ["commodity_title", "tons_m", "storage_class"]},
                    }],
                },
                height=340,
                alt=f"Top 8 inbound commodity groups moving into {short_label(drill_metro)} in {yr_end}.",
            )


# === TAB 4: DRIVERS AND ECONOMICS ===
with tab4:
    f_left, f_right = st.columns(2)
    with f_left:
        with st.container(border=True):
            q484 = tables["qcew"][
                (tables["qcew"]["industry_code"] == "484")
                & (tables["qcew"]["is_bal_2025"] == 1)
                & (tables["qcew"]["year"].between(2018, 2025))
            ]
            c484 = q484.groupby("year")[["annual_avg_estabs", "emp_bal_2025"]].sum().sort_index()
            c484["avg_size"] = c484["emp_bal_2025"] / c484["annual_avg_estabs"]
            c484["Sites index"] = (c484["annual_avg_estabs"] / c484.loc[2018, "annual_avg_estabs"] * 100.0).round(1)
            c484["Jobs index"] = (c484["emp_bal_2025"] / c484.loc[2018, "emp_bal_2025"] * 100.0).round(1)
            c484_plot = c484.reset_index()
            c484_plot["year"] = c484_plot["year"].astype(str)

            tot_fmcsa = int(tables["fmcsa"]["forhire_carriers"].sum())
            oo_fmcsa = int(tables["fmcsa"]["owner_op_carriers"].sum())
            card_header(
                "Carrier fragmentation (NAICS 484 balanced, 2018–2025)",
                f"Average site shrank {c484.loc[2018, 'avg_size']:.1f} -> {c484.loc[2025, 'avg_size']:.1f} workers; "
                f"{oo_fmcsa:,} single-truck for-hire owner-ops ({oo_fmcsa/tot_fmcsa*100:.1f}% of {tot_fmcsa:,}).",
            )
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "legend": {"top": 0},
                    "grid": {"left": "10%", "right": "5%", "top": 38, "bottom": 32},
                    "dataset": {"source": c484_plot[["year", "Sites index", "Jobs index"]]},
                    "xAxis": {"type": "category"},
                    "yAxis": {"type": "value", "min": 92, "name": "Index (2018 = 100)"},
                    "series": [
                        {"type": "line", "name": "Employer trucking sites", "encode": {"x": "year", "y": "Sites index"}, "lineStyle": {"width": 3}},
                        {"type": "line", "name": "Trucking payroll jobs", "encode": {"x": "year", "y": "Jobs index"}, "lineStyle": {"width": 3}},
                    ],
                },
                height=310,
                alt="Line chart showing balanced NAICS 484 trucking sites rising +28% while payroll jobs dipped -2% from 2018 to 2025.",
            )

    with f_right:
        with st.container(border=True):
            pay_lev = metros_df[metros_df["avg_pay_end"] * metros_df["emp_end"] > 0].copy()
            pay_lev["tons_per_wage_dollar"] = (
                (pay_lev["tons_k_end"] * 1000.0) / (pay_lev["avg_pay_end"] * pay_lev["emp_end"])
            ).round(4)
            pay_lev["short_name"] = pay_lev["faf_name"].map(short_label)
            lev_top = pay_lev.nlargest(10, "tons_per_wage_dollar").sort_values("tons_per_wage_dollar", ascending=True)
            card_header(
                f"Freight handled per payroll dollar ({yr_end})",
                "Corridors moving the largest warehousable tonnage per dollar paid to local transport + warehouse staff.",
            )
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "grid": {"left": "34%", "right": "8%", "top": 18, "bottom": 36},
                    "dataset": {"source": lev_top[["short_name", "tons_per_wage_dollar", "faf_name"]]},
                    "xAxis": {"type": "value", "name": "Tons per payroll dollar ($)", "nameLocation": "middle", "nameGap": 22},
                    "yAxis": {"type": "category"},
                    "series": [{
                        "type": "bar",
                        "name": "Tons / wage $",
                        "encode": {"x": "tons_per_wage_dollar", "y": "short_name", "tooltip": ["faf_name", "tons_per_wage_dollar"]},
                        "label": {"show": True, "position": "right", "formatter": "{@tons_per_wage_dollar}"},
                    }],
                },
                height=310,
                alt=f"Horizontal bar chart of top 10 U.S. freight corridors by warehousable tons moved per payroll dollar in {yr_end}.",
            )

    # Interactive Lease Economics Simulator Card
    with st.container(border=True):
        card_header(
            "Illustrative 10-year lease and staffing simulator",
            "Combines volume-scaled labor (25% fixed core + 75% variable), tight-market wage premium, Year-0 CapEx, and Year-1 ramp-up.",
        )
        tight_wage_k = local_wage_k * (1.0 + wage_premium_pct / 100.0)
        short_npv_m, short_ebitda_m, short_be, short_cf = compute_lease_cashflows(
            shortlist_util, 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate
        )
        avoid_npv_m, avoid_ebitda_m, avoid_be, avoid_cf = compute_lease_cashflows(
            avoid_util, avoid_disc, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, local_wage_k, capex_m, ramp_months, discount_rate
        )
        spread_m = short_npv_m - avoid_npv_m

        if short_be >= 100.0:
            st.warning(
                f"At current inputs, fixed lease + core payroll exceeds 100% capacity margin (break-even = {short_be:.1f}%).",
                icon=":material/warning:",
            )

        tight_payroll_m = headcount * tight_wage_k * (0.25 + 0.75 * shortlist_util / 90.0) / 1000.0
        with st.container(horizontal=True):
            st.metric("Break-even utilization", f"{short_be:.1f}%", f"${tight_payroll_m:.2f}M/yr", delta_color="off", delta_description="Scen A labor cost", border=True)
            st.metric("Scenario A 10-yr NPV (tight)", f"${short_npv_m:+.2f}M", f"${short_ebitda_m:+.2f}M/yr", delta_description=f"+{wage_premium_pct}% wage premium", border=True)
            st.metric("Scenario B 10-yr NPV (oversupplied)", f"${avoid_npv_m:+.2f}M", f"${avoid_ebitda_m:+.2f}M/yr", delta_description="base local wage", border=True)
            st.metric("Illustrative scenario spread", f"${spread_m:+.2f}M", "10-yr gap", delta_color="off", delta_description="Scenario A minus B", border=True)

        ec1, ec2 = st.columns(2)
        with ec1:
            cf_df = pd.DataFrame({
                "Year": [f"Yr {y}" for y in range(11)],
                "Scenario A (Tight)": short_cf,
                "Scenario B (Oversupplied)": avoid_cf,
            })
            st.echarts_chart(
                {
                    "title": {"text": "Cumulative discounted cashflow ($M)", "textStyle": {"fontSize": 13}},
                    "tooltip": {"trigger": "axis"},
                    "legend": {"bottom": 0},
                    "grid": {"left": "12%", "right": "5%", "top": 36, "bottom": 48},
                    "dataset": {"source": cf_df},
                    "xAxis": {"type": "category"},
                    "yAxis": {"type": "value", "name": "$M PV"},
                    "series": [
                        {
                            "type": "line",
                            "name": "Scenario A (Tight)",
                            "encode": {"x": "Year", "y": "Scenario A (Tight)"},
                            "lineStyle": {"width": 3},
                            "markLine": {"symbol": "none", "data": [{"yAxis": 0, "label": {"formatter": "Payback"}}]},
                        },
                        {
                            "type": "line",
                            "name": "Scenario B (Oversupplied)",
                            "encode": {"x": "Year", "y": "Scenario B (Oversupplied)"},
                            "lineStyle": {"width": 3, "type": "dashed"},
                        },
                    ],
                },
                height=320,
                alt="10-year cumulative discounted cashflow curve comparing Scenario A and Scenario B lease economics.",
            )

        with ec2:
            drivers = [
                ("Utilization (±10 pts)",
                 compute_lease_cashflows(max(50, shortlist_util - 10), 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0],
                 compute_lease_cashflows(min(100, shortlist_util + 10), 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0]),
                ("Revenue / sq ft (±20%)",
                 compute_lease_cashflows(shortlist_util, 0.0, dc_sqft, rev_per_sqft * 0.8, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0],
                 compute_lease_cashflows(shortlist_util, 0.0, dc_sqft, rev_per_sqft * 1.2, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0]),
                ("Rent & OpEx / sq ft (±20%)",
                 compute_lease_cashflows(shortlist_util, 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft * 1.2, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0],
                 compute_lease_cashflows(shortlist_util, 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft * 0.8, headcount, tight_wage_k, capex_m, ramp_months, discount_rate)[0]),
                ("Loaded labor pay (±20%)",
                 compute_lease_cashflows(shortlist_util, 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k * 1.2, capex_m, ramp_months, discount_rate)[0],
                 compute_lease_cashflows(shortlist_util, 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k * 0.8, capex_m, ramp_months, discount_rate)[0]),
                ("Year-0 CapEx (±20%)",
                 compute_lease_cashflows(shortlist_util, 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m * 1.2, ramp_months, discount_rate)[0],
                 compute_lease_cashflows(shortlist_util, 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m * 0.8, ramp_months, discount_rate)[0]),
            ]
            torn = pd.DataFrame(drivers, columns=["Driver", "Down", "Up"])
            torn["Downside delta ($M)"] = (torn["Down"] - short_npv_m).round(2)
            torn["Upside delta ($M)"] = (torn["Up"] - short_npv_m).round(2)
            torn["Swing"] = (torn["Up"] - torn["Down"]).abs()
            torn = torn.sort_values("Swing", ascending=True)

            st.echarts_chart(
                {
                    "title": {"text": f"Sensitivity vs. Scenario A base (${short_npv_m:+.2f}M NPV)", "textStyle": {"fontSize": 13}},
                    "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "legend": {"bottom": 0},
                    "grid": {"left": "32%", "right": "6%", "top": 36, "bottom": 48},
                    "dataset": {"source": torn[["Driver", "Downside delta ($M)", "Upside delta ($M)"]]},
                    "xAxis": {"type": "value", "name": "NPV impact ($M)"},
                    "yAxis": {"type": "category"},
                    "series": [
                        {"type": "bar", "name": "Downside impact", "stack": "s", "itemStyle": {"color": "#B91C1C"}, "encode": {"x": "Downside delta ($M)", "y": "Driver"}},
                        {"type": "bar", "name": "Upside impact", "stack": "s", "itemStyle": {"color": "#1B7837"}, "encode": {"x": "Upside delta ($M)", "y": "Driver"}},
                    ],
                },
                height=320,
                alt="Tornado bar chart ranking NPV sensitivity across utilization, revenue, rent, payroll, and Year-0 CapEx.",
            )
