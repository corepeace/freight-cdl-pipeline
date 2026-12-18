"""
Warehouse site check — Interactive freight demand, labor capacity, and
lease economics explorer powered by Azure MySQL and Question/analytics_core.py.
"""

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
from fpdf import FPDF

ROOT = Path(__file__).resolve().parent
QUESTION_DIR = ROOT / "Question"
if str(QUESTION_DIR) not in sys.path:
    sys.path.insert(0, str(QUESTION_DIR))

from analytics_core import compute_metro_panel, load_warehouse_tables  # noqa: E402

DATA_LABEL = "Repo data" if os.getenv("DATA_SOURCE", "").lower() == "files" else "Azure MySQL"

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
@st.cache_data(ttl=3600, show_spinner=f"Loading warehouse tables from {DATA_LABEL}...")
def get_warehouse_data() -> dict:
    return load_warehouse_tables()


@st.cache_data
def get_county_centroids() -> pd.DataFrame:
    df = pd.read_csv(ROOT / "QCEW" / "county_centroids.csv", dtype={"area_fips": str})
    df["area_fips"] = df["area_fips"].str.zfill(5)
    return df


def run_monte_carlo_npv(
    util_pct: float,
    util_std_pct: float,
    dc_sqft: float,
    rev_sqft: float,
    rate_std_pct: float,
    lease_sqft: float,
    workers: int,
    wage_k: float,
    wage_std_pct: float,
    init_capex_m: float,
    ramp_mo: int,
    wacc_pct: float,
    n_sims: int = 5000,
) -> tuple[list[float], list[float], list[float], float, float]:
    """Run vectorized 5,000-trial Monte Carlo over 10 yrs; return (P10, P50, P90 curves, Prob>0 %, P50 NPV)."""
    rng = np.random.default_rng(42)
    sim_util = np.clip(rng.normal(util_pct, max(0.5, util_std_pct), n_sims), 35.0, 100.0)
    sim_rev = np.clip(rng.normal(rev_sqft, max(0.05, rev_sqft * rate_std_pct / 100.0), n_sims), 4.0, 60.0)
    sim_wage = np.clip(rng.normal(wage_k, max(0.2, wage_k * wage_std_pct / 100.0), n_sims), 25.0, 180.0)
    sim_ramp = rng.uniform(max(0.0, ramp_mo - 2.0), min(12.0, ramp_mo + 3.0), n_sims) if ramp_mo > 0 else np.zeros(n_sims)

    core_share = 0.25
    annual_payroll = workers * (sim_wage * 1000.0) * (core_share + (1.0 - core_share) * sim_util / 90.0)
    fixed_lease = dc_sqft * lease_sqft
    steady_rev = dc_sqft * sim_rev * (sim_util / 100.0)
    steady_ebitda = steady_rev - (fixed_lease + annual_payroll)
    avg_ramp_factor = ((12.0 - sim_ramp) * 1.0 + sim_ramp * 0.65) / 12.0
    yr1_ebitda = steady_rev * avg_ramp_factor - (fixed_lease + annual_payroll)

    r = wacc_pct / 100.0
    paths = np.zeros((n_sims, 11))
    paths[:, 0] = -init_capex_m
    for t in range(1, 11):
        cf = yr1_ebitda if t == 1 else steady_ebitda
        paths[:, t] = paths[:, t - 1] + (cf / ((1.0 + r) ** t)) / 1e6

    p10 = [round(float(v), 2) for v in np.percentile(paths, 10, axis=0)]
    p50 = [round(float(v), 2) for v in np.percentile(paths, 50, axis=0)]
    p90 = [round(float(v), 2) for v in np.percentile(paths, 90, axis=0)]
    prob_pos = float((paths[:, -1] > 0).mean() * 100.0)
    return p10, p50, p90, prob_pos, float(p50[-1])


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


TIER_SHORT = {
    "Closest to freight (Shortlist)": "Top tier",
    "Above U.S. benchmark (Selective)": "Above U.S.",
    "Hiring far ahead of freight": "Hiring ahead",
    "Small hubs where freight grew faster": "Small hubs",
    "Other U.S. metros": "Other metros",
}


def fmt_signed_m(val: float, decimals: int = 2) -> str:
    """Format signed millions with sign before dollar symbol (+$1.96M, -$4.61M)."""
    sign = "-" if round(val, decimals) < 0 else "+"
    return f"{sign}${abs(val):.{decimals}f}M"


def fmt_cold_jobs(emp: float, rep: int, total: int, *, compact: bool = False) -> str:
    """Format 6-digit cold-storage jobs so 0 reporting counties reads 'Not published', never '0'."""
    if int(rep) == 0:
        return f"Not published (0/{int(total)} cntys)" if compact else f"Not published (0 of {int(total)} counties reporting)"
    return f"{int(emp):,} ({int(rep)}/{int(total)} cntys)" if compact else f"{emp:,.0f} jobs ({int(rep)} of {int(total)} counties reporting)"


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
        f"- **Refrigerated warehousing (BLS NAICS 493120):** {fmt_cold_jobs(row['cold_wh_emp'], row['cold_wh_rep_counties'], row['zone_total_counties'])}",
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
        f"*Source: Warehouse site check (BTS FAF5.7.1 + BLS QCEW + BLS CPI-U + DOT FMCSA Motor Carrier Census, {DATA_LABEL}).*",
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
            badge = " :green-badge[:material/calculate: Engine-computed]" if certified else ""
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
    st.error(f"Could not load data from {DATA_LABEL}: {exc}", icon=":material/error:")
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
        st.badge(f"{DATA_LABEL} · 2018–2024", icon=":material/database:", color="orange")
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
metros_df["tier_short"] = metros_df["tier"].map(TIER_SHORT).fillna(metros_df["tier"])
top_n_df["tier_short"] = top_n_df["tier"].map(TIER_SHORT).fillna(top_n_df["tier"])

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
                col_t = "tier_short" if "tier_short" in source_df.columns and tier_name in set(source_df["tier_short"]) else "tier"
                sub = source_df[source_df[col_t] == tier_name] if tier_name in set(source_df[col_t]) else source_df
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
    st.info(
        "Lease, staffing & 5,000-trial Monte Carlo controls now run inside **Drivers and economics** for instant partial-rerun speed.",
        icon=":material/bolt:",
    )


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
above_us_df = top_n_df[top_n_df["gap_log_pts"] >= us_stats["us_gap_log"]]
top_tier_count = len(above_us_df)
top_leader = top_n_df[top_n_df["is_shortlist"]].iloc[0] if not top_n_df[top_n_df["is_shortlist"]].empty else top_n_df.iloc[0]
top_tier_hi = float(above_us_df["gap_log_pts"].max()) if top_tier_count else float(top_leader["gap_log_pts"])
top_tier_lo = float(above_us_df["gap_log_pts"].min()) if top_tier_count else float(top_leader["gap_log_pts"])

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
        "Top tier (unranked)",
        f"{top_tier_count} markets",
        f"{top_tier_lo:+.1f} to {top_tier_hi:+.1f} pts" if top_tier_count > 1 else f"{top_tier_hi:+.1f} pts",
        delta_color="off",
        delta_description="order shifts without 2024",
        border=True,
        help=f"Top {displayed_n} markets above the U.S. benchmark ({us_stats['us_gap_log']:+.1f} pts); membership holds across tests, order shifts if 2024 is excluded.",
    )


# ---------------------------------------------------------------------------
# 8. EDITORIAL EXECUTIVE BRIEF CARD & TOP-TIER QUICK PILLS
# ---------------------------------------------------------------------------
top_tier_df = above_us_df.head(6)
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
        cold_brief_txt = (
            f"refrigerated-warehousing employment is **not published** (**0 of {int(focus_row['zone_total_counties'])}** counties reporting)."
            if int(focus_row["cold_wh_rep_counties"]) == 0
            else f"and **`{int(focus_row['cold_wh_emp']):,}`** refrigerated-warehousing jobs (**{int(focus_row['cold_wh_rep_counties'])} of {int(focus_row['zone_total_counties'])}** counties reporting)."
        )
        st.markdown(
            f"**{short_label(focus_row['faf_name'])}** moved **{focus_row['tons_k_end']/1000:.1f}M tons** "
            f"(**{focus_row['rail_intermodal_share_pct']:.1f}%** rail + intermodal) with a Hiring vs. Freight Gap of "
            f"**`{focus_row['gap_log_pts']:+.1f}` log pts** vs. the **`{us_stats['us_gap_log']:+.1f}`** U.S. benchmark. "
            f"Real pay moved **`{focus_row['real_pay_growth_pct']:+.1f}%`** ({yr_end} nominal avg **`${focus_row['avg_pay_end']:,.0f}`**); "
            f"FMCSA lists **`{focus_row['forhire_carriers']:,.0f}`** active for-hire carriers; {cold_brief_txt}"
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
    "Top tier": "#1B7837",
    "Above U.S.": "#008A7B",
    "Hiring ahead": "#B91C1C",
    "Small hubs": "#0369A1",
    "Other metros": "#94A3B8",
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
    bar_tiers = [t for t in TIER_COLORS if t in set(bar_src["tier_short"])]

    with c_left:
        with st.container(border=True):
            card_header(
                f"Top {displayed_n} markets ranked by gap",
                "Click any bar to inspect that metro across all tabs.",
            )
            bar_datasets = [{"source": bar_src[["faf_name", "short_name", "gap_round", "tier_short", "tons_m", "tons_log_r", "emp_log_r"]]}]
            bar_series = []
            for idx_t, t_name in enumerate(bar_tiers, start=1):
                bar_datasets.append({"transform": {"type": "filter", "config": {"dimension": "tier_short", "=": t_name}}})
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
                    "legend": {"top": 0, "itemGap": 12},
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
    scat_tiers = [t for t in TIER_COLORS if t in set(scat_src["tier_short"])]

    with c_right:
        with st.container(border=True):
            card_header(
                f"Hiring vs. freight growth across {len(scat_src)} metros",
                "Bubble area reflects inbound tons; dashed diagonal shows 1:1 parity.",
            )
            scat_datasets = [{"source": scat_src[["faf_name", "short_name", "emp_log_r", "tons_log_r", "gap_round", "tons_m", "tier_short"]]}]
            scat_series = []
            for idx_t, t_name in enumerate(scat_tiers, start=1):
                scat_datasets.append({"transform": {"type": "filter", "config": {"dimension": "tier_short", "=": t_name}}})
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
                "name": "1:1 parity",
                "showSymbol": False,
                "lineStyle": {"type": "dashed", "width": 1.4},
                "data": [[p_lo, p_lo], [p_hi, p_hi]],
                "silent": True,
            })
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item"},
                    "legend": {"top": 0, "itemGap": 10},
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

    # Head-to-Head Market Comparison + 6-Axis Radar (if user picks a second market)
    if compare_market != "None" and compare_market in set(metros_df["faf_name"]):
        comp_row = metros_df[metros_df["faf_name"] == compare_market].iloc[0]
        with st.container(border=True):
            card_header(
                f"Side-by-side comparison: {short_label(selected_market)} vs. {short_label(compare_market)}",
                "Compare any two qualifying markets across volume, labor tightness, carrier depth, and multi-axis radar.",
            )
            cmp_col1, cmp_col2 = st.columns([1.05, 1.0], vertical_alignment="center")
            with cmp_col1:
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
                        fmt_cold_jobs(focus_row["cold_wh_emp"], focus_row["cold_wh_rep_counties"], focus_row["zone_total_counties"], compact=True),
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
                        fmt_cold_jobs(comp_row["cold_wh_emp"], comp_row["cold_wh_rep_counties"], comp_row["zone_total_counties"], compact=True),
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
            with cmp_col2:
                def _norm(val: float, series: pd.Series) -> float:
                    lo, hi = float(series.min()), float(series.max())
                    return round(max(0.0, min(100.0, (val - lo) / (hi - lo) * 100.0)), 1) if hi > lo else 50.0

                oo_series = np.where(metros_df["forhire_carriers"] > 0, metros_df["owner_op_carriers"] / metros_df["forhire_carriers"] * 100.0, 0.0)
                f_oo = float(focus_row["owner_op_carriers"] / focus_row["forhire_carriers"] * 100.0) if focus_row["forhire_carriers"] > 0 else 0.0
                c_oo = float(comp_row["owner_op_carriers"] / comp_row["forhire_carriers"] * 100.0) if comp_row["forhire_carriers"] > 0 else 0.0

                r_vec_a = [
                    _norm(float(focus_row["tons_k_end"]), metros_df["tons_k_end"]),
                    _norm(float(focus_row["gap_log_pts"]), metros_df["gap_log_pts"]),
                    _norm(float(focus_row["real_pay_growth_pct"]), metros_df["real_pay_growth_pct"]),
                    _norm(float(focus_row["rail_intermodal_share_pct"]), metros_df["rail_intermodal_share_pct"]),
                    _norm(float(focus_row["forhire_carriers"]), metros_df["forhire_carriers"]),
                    _norm(f_oo, pd.Series(oo_series)),
                ]
                r_vec_b = [
                    _norm(float(comp_row["tons_k_end"]), metros_df["tons_k_end"]),
                    _norm(float(comp_row["gap_log_pts"]), metros_df["gap_log_pts"]),
                    _norm(float(comp_row["real_pay_growth_pct"]), metros_df["real_pay_growth_pct"]),
                    _norm(float(comp_row["rail_intermodal_share_pct"]), metros_df["rail_intermodal_share_pct"]),
                    _norm(float(comp_row["forhire_carriers"]), metros_df["forhire_carriers"]),
                    _norm(c_oo, pd.Series(oo_series)),
                ]
                st.echarts_chart(
                    {
                        "tooltip": {},
                        "legend": {"top": 0},
                        "radar": {
                            "center": ["50%", "56%"],
                            "radius": "66%",
                            "indicator": [
                                {"name": "Freight scale", "max": 100},
                                {"name": "Gap discipline", "max": 100},
                                {"name": "Wage pressure", "max": 100},
                                {"name": "Rail + intermodal", "max": 100},
                                {"name": "Carrier pool", "max": 100},
                                {"name": "Owner-op share", "max": 100},
                            ],
                        },
                        "series": [{
                            "type": "radar",
                            "data": [
                                {"value": r_vec_a, "name": short_label(selected_market), "areaStyle": {"opacity": 0.2}},
                                {"value": r_vec_b, "name": short_label(compare_market), "areaStyle": {"opacity": 0.15}},
                            ],
                        }],
                    },
                    height=380,
                    alt=f"Six-axis radar profile comparing {short_label(selected_market)} against {short_label(compare_market)} normalized across all qualifying metros.",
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
    tight_tiers = [t for t in TIER_COLORS if t in set(tight_df["tier_short"])]

    with t_left:
        with st.container(border=True):
            card_header(
                f"Workload change vs. real wage growth ({yr_start}–{yr_end})",
                f"CPI-U factor {us_stats['cpi_ratio']:.3f}x · Top-right quadrant indicates tightest labor competition.",
            )
            t_datasets = [{"source": tight_df[["faf_name", "short_name", "tpw_chg_r", "pay_chg_r", "tier_short", "trade_school_sites"]]}]
            t_series = []
            for idx_t, t_name in enumerate(tight_tiers, start=1):
                t_datasets.append({"transform": {"type": "filter", "config": {"dimension": "tier_short", "=": t_name}}})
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
                    "legend": {"top": 0, "itemGap": 12},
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

    # County drill-down card (3D PyDeck spatial view + Wage vs Hiring scatter)
    with st.container(border=True):
        hdr_cnty = card_header(
            f"County breakdown inside {selected_market}",
            "Explore 3D county spatial clusters or pay vs. hiring scatter before selecting submarkets.",
        )
        cnty_view = hdr_cnty.segmented_control(
            "County view",
            ["3D map", "Scatter"],
            default="3D map",
            required=True,
            label_visibility="collapsed",
            key="cnty_view_mode",
        )
        c_sub = (
            focus_cnty.merge(get_county_centroids(), on="area_fips", how="left")
            .sort_values("emp_end", ascending=False)
            .copy()
        )
        c_sub["county_label"] = c_sub["area_title"].fillna(c_sub["area_fips"])
        c_sub["owner_op_pct"] = np.where(
            c_sub["forhire_carriers"] > 0,
            c_sub["owner_op_carriers"] / c_sub["forhire_carriers"] * 100.0,
            0.0,
        )
        c_sub["emp_log_r"] = c_sub["emp_log_chg"].round(1)
        c_sub["pay_end_r"] = c_sub["pay_end"].round(0)

        cd1, cd2 = st.columns([1.05, 1.15])
        with cd1:
            if c_sub.empty:
                st.caption("No balanced counties met the active coverage filters in this zone.")
            elif cnty_view == "3D map":
                c_geo = c_sub.dropna(subset=["lat", "lon"]).copy()
                if c_geo.empty:
                    st.caption("No county coordinates available for this metro.")
                else:
                    metric_map = {
                        "Logistics jobs": "emp_end",
                        "For-hire carriers": "forhire_carriers",
                        "Avg annual pay": "pay_end",
                    }
                    pillar_choice = st.segmented_control(
                        "3D column height metric",
                        list(metric_map.keys()),
                        default="Logistics jobs",
                        required=True,
                        key="pydeck_metric",
                    )
                    col_k = metric_map[pillar_choice]
                    max_v = max(1.0, float(c_geo[col_k].max()))
                    c_geo["elev_m"] = (c_geo[col_k] / max_v) * 28000.0
                    # Warm terracotta (faster hiring) vs forest green (disciplined hiring)
                    c_geo["r_col"] = np.where(c_geo["emp_log_chg"] > 25, 194, 27).astype(int)
                    c_geo["g_col"] = np.where(c_geo["emp_log_chg"] > 25, 65, 120).astype(int)
                    c_geo["b_col"] = np.where(c_geo["emp_log_chg"] > 25, 12, 55).astype(int)
                    c_geo["emp_fmt"] = c_geo["emp_end"].map(lambda v: f"{v:,.0f}")
                    c_geo["pay_fmt"] = c_geo["pay_end"].map(lambda v: f"${v:,.0f}")
                    c_geo["carriers_fmt"] = c_geo["forhire_carriers"].map(lambda v: f"{v:,.0f}")
                    c_geo["oo_fmt"] = c_geo["owner_op_pct"].map(lambda v: f"{v:.1f}%")

                    layer = pdk.Layer(
                        "ColumnLayer",
                        data=c_geo,
                        get_position=["lon", "lat"],
                        get_elevation="elev_m",
                        elevation_scale=1,
                        radius=6500,
                        get_fill_color=["r_col", "g_col", "b_col", 215],
                        pickable=True,
                        auto_highlight=True,
                    )
                    view_state = pdk.ViewState(
                        latitude=float(c_geo["lat"].mean()),
                        longitude=float(c_geo["lon"].mean()),
                        zoom=7.4,
                        pitch=45,
                        bearing=-15,
                    )
                    st.pydeck_chart(
                        pdk.Deck(
                            layers=[layer],
                            initial_view_state=view_state,
                            map_style=None,
                            tooltip={
                                "html": (
                                    "<b>{county_label}</b><br/>"
                                    "Jobs: {emp_fmt}<br/>"
                                    "Avg Pay: {pay_fmt}<br/>"
                                    "For-Hire Carriers: {carriers_fmt} ({oo_fmt} owner-op)"
                                )
                            },
                        ),
                        height=330,
                        alt=f"3D PyDeck column map of counties in {selected_market} extruded by {pillar_choice}.",
                    )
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
        & (faf_raw["dms_mode"].isin(selected_modes))
    ].copy()
    yr_label = f"{yr_end} provisional" if yr_end >= 2024 else str(yr_end)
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
            hdr_mix = card_header(f"Facility engineering spec by inbound cargo mix ({yr_label})", "Separates perishable cold-chain (SCTG 03, 05) from mixed food (07), secure/high-value, and dry storage.")
            inc_bulk = hdr_mix.toggle("Include bulk freight", value=False, key="inc_bulk_toggle")
            mix_work = faf_mix if inc_bulk else faf_mix[faf_mix["storage_class"] != "Bulk (non-warehouse)"]
            classes_order = [
                "Cold-chain (perishable)",
                "Food & beverage (mixed/dry)",
                "Secure / high-value",
                "General dry",
            ] + (["Bulk (non-warehouse)"] if inc_bulk else [])
            class_short = {
                "Cold-chain (perishable)": "Cold-chain",
                "Food & beverage (mixed/dry)": "Mixed food",
                "Secure / high-value": "High-value",
                "General dry": "General dry",
                "Bulk (non-warehouse)": "Bulk",
            }

            ordered_names = top_n_df.sort_values("gap_log_pts", ascending=False)["faf_name"].tolist()
            mix_tbl = (
                mix_work.pivot_table(index="faf_name", columns="storage_class", values="tons_thousand", aggfunc="sum", fill_value=0.0)
                .reindex(index=ordered_names, columns=classes_order, fill_value=0.0)
            )
            mix_pct = (mix_tbl.div(mix_tbl.sum(axis=1), axis=0) * 100.0).fillna(0.0).round(1)
            mix_pct_plot = mix_pct.iloc[::-1].rename(columns=class_short).reset_index()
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
                    "name": class_short[cls],
                    "stack": "total",
                    "itemStyle": {"color": class_colors[cls]},
                    "encode": {"x": class_short[cls], "y": "short_name"},
                }
                for cls in classes_order
            ]
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "legend": {"top": 0, "itemGap": 12},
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

            cold_rep_d = int(d_meta["cold_wh_rep_counties"])
            cold_tot_d = int(d_meta["zone_total_counties"])
            with st.container(horizontal=True):
                st.metric("Rail + intermodal share", f"{d_meta['rail_intermodal_share_pct']:.1f}%", border=True)
                st.metric(
                    "Cold storage jobs (493120)",
                    "Not published" if cold_rep_d == 0 else f"{d_meta['cold_wh_emp']:,.0f}",
                    f"{cold_rep_d} of {cold_tot_d} counties",
                    delta_color="off",
                    delta_description="BLS disclosure suppressed" if cold_rep_d == 0 else "reporting disclosed data",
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

    # Full-width Mode -> Storage Class Sankey diagram for selected drill market
    with st.container(border=True):
        card_header(
            f"Freight mode to warehouse storage flow ({short_label(drill_metro)}, {yr_label})",
            "Maps how Truck (1), Rail (2), and Intermodal (5) flows allocate across warehouse engineering profiles.",
        )
        mode_labels = {"1": "Truck (1)", "2": "Rail (2)", "5": "Intermodal (5)"}
        sankey_df = (
            mix_work[mix_work["faf_name"] == drill_metro]
            .assign(mode_label=lambda d: d["dms_mode"].map(mode_labels).fillna(d["dms_mode"]))
            .groupby(["mode_label", "storage_class"], as_index=False)["tons_thousand"]
            .sum()
        )
        sankey_df = sankey_df[sankey_df["tons_thousand"] > 0]
        if sankey_df.empty:
            st.caption("No flows available for Sankey breakdown under active filters.")
        else:
            node_names = list(dict.fromkeys(list(sankey_df["mode_label"]) + list(sankey_df["storage_class"])))
            nodes = [{"name": n} for n in node_names]
            links = [
                {
                    "source": r["mode_label"],
                    "target": r["storage_class"],
                    "value": round(float(r["tons_thousand"]) / 1000.0, 2),
                }
                for _, r in sankey_df.iterrows()
            ]
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "item"},
                    "series": [{
                        "type": "sankey",
                        "emphasis": {"focus": "adjacency"},
                        "nodeWidth": 18,
                        "nodeGap": 14,
                        "data": nodes,
                        "links": links,
                        "lineStyle": {"color": "gradient", "curveness": 0.5, "opacity": 0.45},
                    }],
                },
                height=290,
                alt=f"Sankey flow diagram mapping inbound truck, rail, and intermodal tonnage into warehouse storage classes for {short_label(drill_metro)}.",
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
            st.caption(
                "Gulf Coast hubs (Lake Charles, Beaumont, Baton Rouge) lead on tons per payroll dollar because heavy chemical and refined-petroleum shipments dominate their mix rather than labor-intensive parcel or cold-chain warehousing."
            )

    # Isolated @st.fragment Lease + Monte Carlo Simulator Card
    @st.fragment
    def render_lease_simulator(market_name: str, base_pay_k: float) -> None:
        with st.container(border=True):
            card_header(
                f"Illustrative 10-year lease & 5,000-trial Monte Carlo simulator ({short_label(market_name)})",
                "Isolated fragment: drag sliders below for instant updates with zero page reload. Combines 25% fixed core labor, wage premium, CapEx & ramp uncertainty.",
            )
            with st.expander("Scenario & Monte Carlo assumptions", icon=":material/tune:", expanded=True):
                s1, s2, s3 = st.columns(3)
                with s1:
                    dc_sqft = st.slider("Warehouse size (sq ft)", 100_000, 600_000, 250_000, 25_000, key="mc_sqft")
                    rev_per_sqft = st.slider("Revenue at 100% capacity ($/sq ft/yr)", 20.0, 50.0, 34.5, 0.5, key="mc_rev")
                    lease_opex_sqft = st.slider("Rent + fixed OpEx excl. labor ($/sq ft/yr)", 6.0, 16.0, 9.8, 0.2, key="mc_lease")
                    headcount = st.slider(
                        "Staff needed at 90% utilization (headcount)",
                        25, 180, 50, 5, key="mc_hc",
                        help="Staff needed at 90% utilization (25% core fixed + 75% scales with volume).",
                    )
                with s2:
                    local_wage_k = st.slider(
                        "Annual loaded pay per worker ($K/yr)",
                        40.0, 110.0, min(110.0, max(40.0, round(base_pay_k * 1.15, 1))), 1.0, key="mc_wage",
                        help="Defaults to ~1.15x Focus market BLS average pay.",
                    )
                    wage_premium_pct = st.slider("Tight-market wage premium (%)", 0, 12, 6, 1, key="mc_prem")
                    capex_m = st.slider("Year-0 racking & fit-out CapEx ($M)", 0.5, 8.0, 2.5, 0.25, key="mc_capex")
                    ramp_months = st.slider("Year-1 ramp-up period (months)", 0, 12, 6, 1, key="mc_ramp")
                with s3:
                    shortlist_util = st.slider("Scenario A utilization (%)", 70, 98, 90, 1, key="mc_util_a")
                    avoid_util = st.slider("Scenario B utilization (%)", 50, 88, 72, 1, key="mc_util_b")
                    avoid_disc = st.slider("Oversupplied rate discount (%)", 0, 15, 6, 1, key="mc_disc")
                    discount_rate = st.slider("Discount rate / WACC (%)", 5.0, 12.0, 8.0, 0.5, key="mc_wacc")
                mc1, mc2, mc3 = st.columns(3)
                with mc1:
                    util_vol = st.slider("Monte Carlo utilization std dev (pts)", 1.0, 12.0, 5.0, 0.5, key="mc_uvol")
                with mc2:
                    rate_vol = st.slider("Monte Carlo rate volatility (%)", 1.0, 15.0, 6.0, 0.5, key="mc_rvol")
                with mc3:
                    wage_vol = st.slider("Monte Carlo payroll volatility (%)", 1.0, 12.0, 4.0, 0.5, key="mc_wvol")
                st.caption("Scenario A/B utilization & Monte Carlo volatilities are editable assumptions, not derived from public data.")

            tight_wage_k = local_wage_k * (1.0 + wage_premium_pct / 100.0)
            short_npv_m, short_ebitda_m, short_be, short_cf = compute_lease_cashflows(
                shortlist_util, 0.0, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, tight_wage_k, capex_m, ramp_months, discount_rate
            )
            avoid_npv_m, avoid_ebitda_m, _, avoid_cf = compute_lease_cashflows(
                avoid_util, avoid_disc, dc_sqft, rev_per_sqft, lease_opex_sqft, headcount, local_wage_k, capex_m, ramp_months, discount_rate
            )
            p10, p50, p90, prob_pos, p50_npv = run_monte_carlo_npv(
                shortlist_util, util_vol, dc_sqft, rev_per_sqft, rate_vol, lease_opex_sqft,
                headcount, tight_wage_k, wage_vol, capex_m, ramp_months, discount_rate,
            )

            if short_be >= 100.0:
                st.warning(
                    f"At current inputs, fixed lease + core payroll exceeds 100% capacity margin (break-even = {short_be:.1f}%).",
                    icon=":material/warning:",
                )

            tight_payroll_m = headcount * tight_wage_k * (0.25 + 0.75 * shortlist_util / 90.0) / 1000.0
            with st.container(horizontal=True):
                st.metric("Break-even utilization", f"{short_be:.1f}%", f"${tight_payroll_m:.2f}M/yr", delta_color="off", delta_description="Scen A labor", border=True)
                st.metric("Prob(Scenario A NPV > 0)", f"{prob_pos:.1f}%", "5,000 trials", delta_color="off", delta_description="Monte Carlo win rate", border=True)
                st.metric("P50 median NPV (tight)", fmt_signed_m(p50_npv, 2), f"{fmt_signed_m(short_ebitda_m, 2)}/yr", delta_description=f"P10 {fmt_signed_m(p10[-1], 1)} / P90 {fmt_signed_m(p90[-1], 1)}", border=True)
                st.metric("Scenario B 10-yr NPV (oversupplied)", fmt_signed_m(avoid_npv_m, 2), f"{fmt_signed_m(avoid_ebitda_m, 2)}/yr", delta_description="base local wage", border=True)
                st.metric("Deterministic spread", fmt_signed_m(short_npv_m - avoid_npv_m, 2), "10-yr gap", delta_color="off", delta_description="Scenario A minus B", border=True)

            fan_df = pd.DataFrame({
                "Year": [f"Yr {y}" for y in range(11)],
                "p10": p10,
                "width": [round(hi - lo, 2) for lo, hi in zip(p10, p90)],
                "P50 Median (Tight)": p50,
                "p90": p90,
                "Scenario B (Oversupplied)": avoid_cf,
            })
            band = {
                "type": "line",
                "name": "Scenario A P10-P90",
                "stack": "band",
                "stackStrategy": "all",
                "showSymbol": False,
                "tooltip": {"show": False},
                "lineStyle": {"width": 0},
            }
            st.echarts_chart(
                {
                    "title": {"text": "Monte Carlo cumulative NPV fan (P10-P90)", "textStyle": {"fontSize": 13}},
                    "tooltip": {"trigger": "axis"},
                    "legend": {"bottom": 0},
                    "grid": {"left": "8%", "right": "4%", "top": 38, "bottom": 48},
                    "dataset": {"source": fan_df},
                    "xAxis": {"type": "category"},
                    "yAxis": {"type": "value", "name": "$M PV"},
                    "series": [
                        {**band, "encode": {"x": "Year", "y": "p10"}},
                        {**band, "encode": {"x": "Year", "y": "width"}, "areaStyle": {"opacity": 0.22}},
                        {
                            "type": "line",
                            "name": "Scenario A P50",
                            "encode": {"x": "Year", "y": "P50 Median (Tight)", "tooltip": ["p90", "P50 Median (Tight)", "p10", "Scenario B (Oversupplied)"]},
                            "lineStyle": {"width": 3},
                            "markLine": {"symbol": "none", "data": [{"yAxis": 0, "label": {"formatter": "Payback"}}]},
                        },
                        {
                            "type": "line",
                            "name": "Scenario B (Oversupplied)",
                            "encode": {"x": "Year", "y": "Scenario B (Oversupplied)"},
                            "lineStyle": {"width": 2.5, "type": "dashed"},
                        },
                    ],
                },
                height=340,
                alt="5,000-trial Monte Carlo P10-P90 cumulative cashflow fan chart comparing Scenario A tight market against Scenario B oversupplied market.",
            )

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
                    "title": {"text": f"Sensitivity vs. Scenario A base ({fmt_signed_m(short_npv_m, 2)} NPV)", "textStyle": {"fontSize": 13}},
                    "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "legend": {"bottom": 0},
                    "grid": {"left": "22%", "right": "5%", "top": 38, "bottom": 48},
                    "dataset": {"source": torn[["Driver", "Downside delta ($M)", "Upside delta ($M)"]]},
                    "xAxis": {"type": "value", "name": "NPV impact ($M)"},
                    "yAxis": {"type": "category"},
                    "series": [
                        {"type": "bar", "name": "Downside impact", "stack": "s", "itemStyle": {"color": "#B91C1C"}, "encode": {"x": "Downside delta ($M)", "y": "Driver"}},
                        {"type": "bar", "name": "Upside impact", "stack": "s", "itemStyle": {"color": "#1B7837"}, "encode": {"x": "Upside delta ($M)", "y": "Driver"}},
                    ],
                },
                height=310,
                alt="Tornado bar chart ranking NPV sensitivity across utilization, revenue, rent, payroll, and Year-0 CapEx.",
            )

    render_lease_simulator(selected_market, default_wage)
