"""
Warehouse Site Check: executive decision app.

Design layer only. Every number comes from the pipeline engine
(Question/analytics_core.py: load_warehouse_tables + compute_metro_panel),
which this app calls live on every change of settings. The app adds layout,
charts, a market memo and an illustrative lease calculator on top.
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

from analytics_core import compute_metro_panel, load_warehouse_tables  # noqa: E402

# ---------------------------------------------------------------------------
# LOOK
# ---------------------------------------------------------------------------
TOP, AHEAD, OTHER, INK, MUTED, LINE = "#1B7837", "#C0392B", "#94A3B8", "#0F172A", "#64748B", "#E2E8F0"
SERIES = ["#2563EB", "#D97706", "#7C3AED", "#0891B2"]

st.set_page_config(page_title="Warehouse Site Check", layout="wide", initial_sidebar_state="collapsed")
st.markdown(
    f"""
    <style>
    .block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1280px; }}
    h1, h2, h3 {{ letter-spacing: -0.01em; }}
    .wsc-eyebrow {{ font-size: .78rem; text-transform: uppercase; letter-spacing: .08em; color: {MUTED}; margin-bottom: .2rem; }}
    .wsc-title {{ font-size: 2.1rem; font-weight: 600; line-height: 1.15; color: {INK}; margin: 0 0 .5rem; }}
    .wsc-lede {{ font-size: 1.15rem; line-height: 1.5; color: {INK}; max-width: 62rem; margin-bottom: .6rem; }}
    .wsc-card {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 12px; padding: 14px 16px; height: 100%; }}
    .wsc-kpi-label {{ font-size: .8rem; color: {MUTED}; margin-bottom: .15rem; }}
    .wsc-kpi-value {{ font-size: 1.9rem; font-weight: 600; color: {INK}; font-variant-numeric: tabular-nums; line-height: 1.15; }}
    .wsc-kpi-note {{ font-size: .75rem; color: {MUTED}; margin-top: .2rem; }}
    .wsc-section {{ font-size: 1.25rem; font-weight: 600; color: {INK}; margin: 1.6rem 0 .1rem; }}
    .wsc-sub {{ color: {MUTED}; font-size: .95rem; margin-bottom: .6rem; max-width: 62rem; }}
    .wsc-pill {{ display: inline-block; font-size: .8rem; padding: 2px 10px; border-radius: 999px; border: 1px solid; margin-left: .4rem; vertical-align: middle; }}
    .wsc-verdict {{ border-left: 4px solid; padding: .6rem .9rem; background: #F8FAFC; border-radius: 6px; margin: .4rem 0 1rem; }}
    div[data-testid="stExpander"] details {{ border-radius: 10px; }}
    </style>
    """,
    unsafe_allow_html=True,
)


def card(label: str, value: str, note: str = "", color: str = INK) -> str:
    return (f'<div class="wsc-card"><div class="wsc-kpi-label">{label}</div>'
            f'<div class="wsc-kpi-value" style="color:{color}">{value}</div>'
            f'<div class="wsc-kpi-note">{note}</div></div>')


def sgn(v: float, d: int = 1) -> str:
    return "—" if pd.isna(v) else f"{v:+.{d}f}"


# ---------------------------------------------------------------------------
# ENGINE: load once, recompute live on every settings change
# ---------------------------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner="Loading warehouse tables…")
def get_warehouse_data():
    return load_warehouse_tables()


try:
    tables = get_warehouse_data()
except Exception as exc:
    st.error(f"Could not load the warehouse tables: {exc}")
    st.info("Check CrossWalk/db_config.env (or DATABASE_URL).")
    st.stop()

CENTROIDS = ROOT / "dashboard_data" / "metro_centroids.csv"

# ---------------------------------------------------------------------------
# HEADER + SETTINGS (top of page, not a sidebar)
# ---------------------------------------------------------------------------
st.markdown('<div class="wsc-eyebrow">Warehouse Site Check · U.S. freight vs. logistics hiring</div>', unsafe_allow_html=True)
st.markdown('<div class="wsc-title">Where hiring outran freight, and where it didn’t</div>', unsafe_allow_html=True)
lede_slot = st.empty()

MODE_OPTIONS = {"Truck": "1", "Rail": "2", "Intermodal": "5"}
c1, c2, c3, c4 = st.columns([1.4, 1.4, 1, 1])
with c1:
    yr_start, yr_end = st.select_slider("Study window", options=list(range(2018, 2025)), value=(2018, 2024),
                                        help="FAF freight for 2024 is provisional.")
    if yr_start >= yr_end:
        yr_end = min(2024, yr_start + 1)
with c2:
    selected_mode_labels = st.multiselect("Freight modes", list(MODE_OPTIONS), default=list(MODE_OPTIONS))
    selected_modes = tuple(MODE_OPTIONS[m] for m in selected_mode_labels) or ("1",)
    if not selected_mode_labels:
        selected_mode_labels = ["Truck"]
with c3:
    top_n = st.selectbox("Large markets compared", [10, 15, 20, 25], index=1)
with c4:
    include_local = st.toggle("Local flows", value=False,
                              help="Include freight moving within a zone. Off: domestic freight arriving from another zone, plus all imports.")
interzone_only = not include_local

with st.expander("Advanced settings"):
    a1, a2, a3, a4 = st.columns(4)
    with a1:
        warehousable_only = st.toggle("Warehousable freight only", value=True,
                                      help="Excludes bulk that never enters a warehouse: gravel, coal, crude, live animals.")
    with a2:
        include_export = st.toggle("Add export staging flows", value=False)
    with a3:
        industry_choice = st.selectbox("Workforce", ["Trucking + warehousing (484 + 493)", "Trucking only (484)", "Warehousing only (493)"])
        selected_inds = {"Trucking + warehousing (484 + 493)": ("484", "493"), "Trucking only (484)": ("484",),
                         "Warehousing only (493)": ("493",)}[industry_choice]
    with a4:
        min_cov = st.slider("Minimum county coverage (%)", 50, 95, 80, 5)
    shortlist_k = st.slider("Shortlist size (top markets beating the U.S. benchmark)", 3, 10, 5)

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
metros_df = metros_df[metros_df["is_metro"]].copy()


def group_of(r) -> str:
    if r["is_shortlist"] or r["tier"].startswith("Above U.S. benchmark"):
        return "top"
    return "ahead" if r["tier"] == "Hiring far ahead of freight" else "other"


GROUP_COLOR = {"top": TOP, "ahead": AHEAD, "other": OTHER}
GROUP_LABEL = {"top": "Top tier: beats the U.S. benchmark", "ahead": "Hiring far ahead of freight", "other": "Other markets"}
metros_df["group"] = metros_df.apply(group_of, axis=1)
top_n_df = top_n_df.copy()
top_n_df["group"] = top_n_df.apply(group_of, axis=1)


def short_name(full: str, all_names: pd.Series) -> str:
    import re
    base = re.sub(r"\s*\([^)]*\)\s*$", "", full)
    base = re.sub(r"\s+[A-Z]{2}(-[A-Z]{2})*$", "", base)
    part = re.search(r"\((\w+) Part\)", full)
    dup = sum(re.sub(r"\s+[A-Z]{2}(-[A-Z]{2})*$", "", re.sub(r"\s*\([^)]*\)\s*$", "", n)) == base for n in all_names) > 1
    return f"{base} ({part.group(1)})" if dup and part else base


metros_df["short"] = metros_df["faf_name"].apply(lambda n: short_name(n, metros_df["faf_name"]))
top_n_df["short"] = top_n_df["faf_name"].apply(lambda n: short_name(n, metros_df["faf_name"]))
n_top_tier = int((top_n_df["gap_log_pts"] > us_stats["us_gap_log"]).sum())

lede_slot.markdown(
    f'<div class="wsc-lede">From {yr_start} to {yr_end}, '
    f'{"warehousable " if warehousable_only else ""}inbound freight changed <b>{sgn(us_stats["us_tons_log"])}</b> log points '
    f'while logistics jobs grew <b>{sgn(us_stats["us_emp_log"])}</b>. Of the {top_n} largest freight markets, '
    f'<b>{n_top_tier}</b> kept hiring closer to freight than the U.S. gap of <b>{sgn(us_stats["us_gap_log"])}</b> points.</div>',
    unsafe_allow_html=True,
)

# Focus market (shared by map, ranking and deep-dive)
rank_order = metros_df.sort_values("tons_k_end", ascending=False)
if "zone" not in st.session_state or st.session_state.zone not in set(metros_df["faf_zone"]):
    best = top_n_df[top_n_df["is_shortlist"]].sort_values("gap_log_pts", ascending=False)
    st.session_state.zone = (best if len(best) else rank_order).iloc[0]["faf_zone"]
focus_row = metros_df[metros_df["faf_zone"] == st.session_state.zone].iloc[0]
selected_market = focus_row["faf_name"]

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
# SMALL PRESENTATION HELPERS (no new analytics: filters mirror analytics_core)
# ---------------------------------------------------------------------------
def inbound(f: pd.DataFrame) -> pd.Series:
    """Same inbound rule as analytics_core."""
    if interzone_only:
        m = ((f["flow_type"] == "domestic") & (f["is_interzone"] == 1)) | (f["flow_type"] == "import")
    else:
        m = f["flow_type"].isin(["domestic", "import"])
    if include_export:
        m = m | (f["flow_type"] == "export_staging")
    return m & f["dms_mode"].isin(selected_modes)


@st.cache_data(show_spinner=False)
def national_trend(_tables, modes, interzone, export, wh_only, inds, y0, y1):
    f = _tables["faf"]
    f = f[inbound(f)].merge(_tables["sctg"][["sctg2", "storage_class"]], on="sctg2")
    if wh_only:
        f = f[f["storage_class"] != "Bulk (non-warehouse)"]
    tons = f.groupby("year")["tons_thousand"].sum()
    q = _tables["qcew"]
    q = q[(q["is_bal_2024"] == 1) & q["industry_code"].isin(inds)]
    jobs = q.pivot_table(index="year", columns="industry_code", values="emp_bal_2024", aggfunc="sum")
    out = pd.DataFrame({"Inbound freight (tons)": tons})
    for code, label in (("484", "Trucking jobs (484)"), ("493", "Warehousing jobs (493)")):
        if code in jobs:
            out[label] = jobs[code]
    out = out.loc[y0:y1]
    return out / out.iloc[0] * 100


def storage_mix(zone: str) -> pd.Series:
    f = tables["faf"]
    f = f[(f["faf_zone"] == zone) & (f["year"] == yr_end) & inbound(f)]
    f = f.merge(tables["sctg"][["sctg2", "storage_class"]], on="sctg2")
    f = f[f["storage_class"] != "Bulk (non-warehouse)"]
    s = f.groupby("storage_class")["tons_thousand"].sum()
    return (s / s.sum() * 100).sort_values(ascending=False) if s.sum() else s


def chart_style(fig, h=360):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", paper_bgcolor="white",
                      font=dict(size=13, color=INK), legend=dict(orientation="h", y=1.08, x=0, title=None),
                      hoverlabel=dict(bgcolor="white"))
    fig.update_xaxes(gridcolor="#F1F5F9", zeroline=False)
    fig.update_yaxes(gridcolor="#F1F5F9", zeroline=False)
    return fig


# ---------------------------------------------------------------------------
# 1. HEADLINE NUMBERS
# ---------------------------------------------------------------------------
k = st.columns(4)
k[0].markdown(card("Inbound freight", f"{sgn(us_stats['us_tons_log'])} pts", f"Log-point change, {yr_start}–{yr_end}"), unsafe_allow_html=True)
k[1].markdown(card("Logistics jobs", f"{sgn(us_stats['us_emp_log'])} pts", f"Log-point change, {yr_start}–{yr_end}"), unsafe_allow_html=True)
k[2].markdown(card("U.S. hiring vs. freight gap", f"{sgn(us_stats['us_gap_log'])} pts", "The benchmark every market is judged against"), unsafe_allow_html=True)
k[3].markdown(card(f"Top {top_n} markets' share of tons", f"{us_stats['top_n_share']:.1f}%", f"Of {yr_end} metro inbound freight"), unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# 2. THE STORY: freight flat, hiring up
# ---------------------------------------------------------------------------
st.markdown('<div class="wsc-section">Freight went flat while warehouse hiring took off</div>', unsafe_allow_html=True)
st.markdown('<div class="wsc-sub">Index, first year = 100. Jobs use one fixed set of counties for every year. FAF freight for 2024 is provisional.</div>', unsafe_allow_html=True)
trend = national_trend(tables, selected_modes, interzone_only, include_export, warehousable_only, selected_inds, yr_start, yr_end)
fig = go.Figure()
for i, col in enumerate(trend.columns):
    fig.add_trace(go.Scatter(x=trend.index, y=trend[col], name=col, mode="lines+markers",
                             line=dict(width=3, color=SERIES[i]), hovertemplate="%{x}: %{y:.1f}<extra>" + col + "</extra>"))
fig.add_hline(y=100, line_dash="dot", line_color=OTHER)
fig.update_xaxes(dtick=1)
st.plotly_chart(chart_style(fig, 340), width="stretch")

# ---------------------------------------------------------------------------
# 3. WHERE THE MARKETS STAND
# ---------------------------------------------------------------------------
st.markdown('<div class="wsc-section">Where the big markets stand</div>', unsafe_allow_html=True)
st.markdown('<div class="wsc-sub">Less negative gap = hiring stayed closer to freight, so fewer new operators compete for the same tons. '
            'Click a market on the map or the ranking to open it below.</div>', unsafe_allow_html=True)
left, right = st.columns([1.25, 1])

with left:
    mp = metros_df.copy()
    if CENTROIDS.exists():
        cen = pd.read_csv(CENTROIDS, dtype={"faf_zone": str})
        cen["faf_zone"] = cen["faf_zone"].str.zfill(3)
        mp = mp.merge(cen, on="faf_zone", how="inner")
        mp["Group"] = mp["group"].map(GROUP_LABEL)
        figm = px.scatter_geo(
            mp.sort_values("tons_k_end", ascending=False), lat="lat", lon="lon", size="tons_k_end", size_max=34,
            color="Group", color_discrete_map={GROUP_LABEL[g]: c for g, c in GROUP_COLOR.items()},
            hover_name="short", custom_data=["faf_zone"], scope="usa",
            hover_data={"gap_log_pts": ":.1f", "tons_log_pct": ":.1f", "emp_log_pct": ":.1f", "tons_k_end": False,
                        "lat": False, "lon": False, "Group": False},
            labels={"gap_log_pts": "Gap (log pts)", "tons_log_pct": "Freight", "emp_log_pct": "Hiring"},
        )
        figm.update_geos(bgcolor="white", landcolor="#F1F5F9", subunitcolor="white", showlakes=False)
        figm.update_traces(marker=dict(line=dict(width=0.8, color="white"), opacity=0.85))
        ev = st.plotly_chart(chart_style(figm, 430), width="stretch", on_select="rerun",
                             selection_mode="points", key="map_sel")
        pts = (ev or {}).get("selection", {}).get("points", []) if isinstance(ev, dict) else getattr(getattr(ev, "selection", None), "points", [])
        if pts and pts[0].get("customdata"):
            z = pts[0]["customdata"][0]
            if z != st.session_state.zone:
                st.session_state.zone = z
                st.rerun()
    else:
        st.info("Map positions file not found (dashboard_data/metro_centroids.csv).")

with right:
    rk = top_n_df.sort_values("gap_log_pts", ascending=True)
    figr = go.Figure(go.Bar(
        x=rk["gap_log_pts"], y=rk["short"], orientation="h", customdata=rk[["faf_zone", "tier"]],
        marker_color=[GROUP_COLOR[g] for g in rk["group"]], text=rk["gap_log_pts"].map(lambda v: f"{v:.1f}"),
        textposition="outside", cliponaxis=False,
        hovertemplate="<b>%{y}</b><br>Gap %{x:.1f} log pts<br>%{customdata[1]}<extra></extra>"))
    figr.add_vline(x=us_stats["us_gap_log"], line_dash="dash", line_color=INK,
                   annotation_text=f"U.S. {sgn(us_stats['us_gap_log'])}", annotation_position="top")
    figr.update_yaxes(categoryorder="array", categoryarray=list(rk["short"]))
    figr.update_layout(showlegend=False)
    figr.update_yaxes(automargin=True)
    figr = chart_style(figr, 430)
    figr.update_layout(margin=dict(l=10, r=30, t=36, b=10))
    evr = st.plotly_chart(figr, width="stretch", on_select="rerun",
                          selection_mode="points", key="rank_sel")
    pts = (evr or {}).get("selection", {}).get("points", []) if isinstance(evr, dict) else getattr(getattr(evr, "selection", None), "points", [])
    if pts and pts[0].get("customdata"):
        z = pts[0]["customdata"][0]
        if z != st.session_state.zone:
            st.session_state.zone = z
            st.rerun()

# ---------------------------------------------------------------------------
# 4. MARKET DEEP-DIVE
# ---------------------------------------------------------------------------
st.markdown('<div class="wsc-section">Market deep-dive</div>', unsafe_allow_html=True)
zones = list(rank_order["faf_zone"])
labels = {r.faf_zone: f"{r.short}  ·  #{int(r.tonnage_rank)} by tons" for r in rank_order.itertuples()}
pick = st.selectbox("Market", zones, index=zones.index(st.session_state.zone), format_func=labels.get, label_visibility="collapsed")
if pick != st.session_state.zone:
    st.session_state.zone = pick
    st.rerun()

g = focus_row["group"]
st.markdown(f'### {focus_row["faf_name"]}<span class="wsc-pill" style="color:{GROUP_COLOR[g]};border-color:{GROUP_COLOR[g]}">'
            f'{GROUP_LABEL[g] if g != "other" else focus_row["tier"]}</span>', unsafe_allow_html=True)
verdict = {
    "top": "Hiring stayed closest to freight here. Fewer new workers were added per ton than in most large markets, which points to "
           "steadier lease-up for a new building. Expect to compete harder for staff, and budget a wage premium.",
    "ahead": "Hiring ran far ahead of freight here. More operators are competing for roughly the same tons, so underwrite a longer "
             "lease-up and favor flexible lease terms.",
    "other": "This market sits between the two groups. Check submarket vacancy and the local labor pool before relying on the metro figure.",
}[g]
st.markdown(f'<div class="wsc-verdict" style="border-color:{GROUP_COLOR[g]}">{verdict}</div>', unsafe_allow_html=True)

beats = focus_row["gap_log_pts"] > us_stats["us_gap_log"]
rep, tot = focus_row.get("cold_wh_rep_counties", 0), focus_row.get("zone_total_counties", 0)
own = focus_row["owner_op_carriers"] / focus_row["forhire_carriers"] * 100 if focus_row["forhire_carriers"] else np.nan
m = st.columns(4)
m[0].markdown(card("Hiring vs. freight gap", f"{sgn(focus_row['gap_log_pts'])} pts", f"U.S. benchmark {sgn(us_stats['us_gap_log'])}",
                   TOP if beats else AHEAD), unsafe_allow_html=True)
m[1].markdown(card("Freight change", f"{sgn(focus_row['tons_log_pct'])} pts", f"{focus_row['tons_k_end']/1000:,.1f}M tons in {yr_end}"), unsafe_allow_html=True)
m[2].markdown(card("Logistics hiring change", f"{sgn(focus_row['emp_log_pct'])} pts", f"{focus_row['emp_end']:,.0f} jobs in {yr_end}"), unsafe_allow_html=True)
m[3].markdown(card("Real average pay change", f"{sgn(focus_row['real_pay_growth_pct'])}%", f"${focus_row['avg_pay_end']:,.0f} average pay, CPI-U adjusted"), unsafe_allow_html=True)
st.write("")
m = st.columns(4)
m[0].markdown(card("Freight per worker change", f"{sgn(focus_row['tons_per_worker_chg_pct'])}%", "Lower = more workers per ton"), unsafe_allow_html=True)
m[1].markdown(card("Rail + intermodal share", f"{focus_row['rail_intermodal_share_pct']:.1f}%", "Of inbound tons"), unsafe_allow_html=True)
m[2].markdown(card("For-hire carriers", f"{focus_row['forhire_carriers']:,.0f}", "" if pd.isna(own) else f"{own:.0f}% single-truck owner-operators"), unsafe_allow_html=True)
m[3].markdown(card("Refrigerated warehousing jobs", f"{focus_row['cold_wh_emp']:,.0f}" if rep else "Not published",
                   f"{int(rep)} of {int(tot)} counties reporting" if rep else "Suppressed in every county"), unsafe_allow_html=True)

mix_col, cnty_col = st.columns([1, 1.4])
with mix_col:
    st.markdown(f"**What arrives: inbound freight by storage type, {yr_end}**")
    mix = storage_mix(focus_row["faf_zone"])
    if len(mix):
        mix_colors = {"General dry": OTHER, "Food & beverage (mixed/dry)": SERIES[1], "Cold-chain (perishable)": SERIES[0],
                      "Secure / high-value": SERIES[2]}
        figx = go.Figure(go.Bar(x=mix.values, y=mix.index, orientation="h", text=[f"{v:.1f}%" for v in mix.values],
                                textposition="outside", cliponaxis=False,
                                marker_color=[mix_colors.get(i, SERIES[3]) for i in mix.index],
                                hovertemplate="%{y}: %{x:.1f}%<extra></extra>"))
        figx.update_xaxes(range=[0, max(100, mix.max() * 1.15)], ticksuffix="%")
        figx.update_yaxes(autorange="reversed")
        st.plotly_chart(chart_style(figx, 240), width="stretch")
    else:
        st.caption("No warehousable inbound freight for this market and settings.")
with cnty_col:
    names = tables["counties"][["area_fips", "area_title"]]
    cn = cnty_df[cnty_df["faf_zone"] == focus_row["faf_zone"]].merge(names, on="area_fips", how="left")
    st.markdown(f"**Counties in this market** ({len(cn)} with complete data)")
    st.dataframe(
        cn.sort_values("emp_end", ascending=False)[["area_title", "emp_end", "emp_log_chg", "pay_end", "real_pay_chg_pct", "forhire_carriers"]],
        hide_index=True, width="stretch", height=260,
        column_config={
            "area_title": st.column_config.TextColumn("County"),
            "emp_end": st.column_config.NumberColumn(f"Jobs {yr_end}", format="%,.0f"),
            "emp_log_chg": st.column_config.NumberColumn("Change (log pts)", format="%+.1f"),
            "pay_end": st.column_config.NumberColumn("Average pay", format="$%,.0f"),
            "real_pay_chg_pct": st.column_config.NumberColumn("Real pay change", format="%+.1f%%"),
            "forhire_carriers": st.column_config.NumberColumn("For-hire carriers", format="%,.0f"),
        },
    )

cnty_named = cnty_df[cnty_df["faf_zone"] == focus_row["faf_zone"]].merge(names, on="area_fips", how="left")
memo_md = build_market_memo(focus_row, cnty_named)
slug = focus_row["short"].replace(" ", "_").replace("(", "").replace(")", "")
st.download_button("Download market memo (PDF)", data=build_market_memo_pdf(memo_md),
                   file_name=f"market_memo_{slug}_{yr_start}_{yr_end}.pdf", mime="application/pdf", type="primary")

# ---------------------------------------------------------------------------
# 5. SITE ECONOMICS (illustrative calculator, reader's own assumptions)
# ---------------------------------------------------------------------------
st.markdown('<div class="wsc-section">What has to be true for a building to work here</div>', unsafe_allow_html=True)
st.markdown(f'<div class="wsc-sub">An illustrative 10-year lease calculator. Every input is your assumption except the wage, which starts '
            f'from {focus_row["short"]}\'s BLS average pay. Scenario A is a tight market with a wage premium; Scenario B an oversupplied one.</div>',
            unsafe_allow_html=True)
default_wage = float(round(focus_row["avg_pay_end"] / 1000.0, 1)) if pd.notna(focus_row["avg_pay_end"]) else 60.0
e1, e2, e3, e4 = st.columns(4)
with e1:
    dc_sqft = st.number_input("Warehouse size (sq ft)", 100_000, 1_000_000, 250_000, 25_000)
    rev_per_sqft = st.number_input("Revenue at full capacity ($/sq ft/yr)", 8.0, 40.0, 19.0, 0.5)
with e2:
    lease_opex_sqft = st.number_input("Rent + fixed costs excl. labor ($/sq ft/yr)", 4.0, 25.0, 9.8, 0.2)
    capex_m = st.number_input("Year-0 racking & fit-out ($M)", 0.0, 20.0, 2.5, 0.25)
with e3:
    headcount = st.number_input("Staff at 90% utilization", 10, 600, 85, 5)
    local_wage_k = st.number_input("Loaded wage per worker ($K/yr)", 30.0, 150.0, min(150.0, max(30.0, round(default_wage * 1.15, 1))), 1.0,
                                   help="Starts at ~1.15× the market's BLS average pay to cover benefits and payroll tax.")
with e4:
    wage_premium_pct = st.slider("Tight-market wage premium (%)", 0, 15, 6)
    ramp_months = st.slider("Year-1 ramp-up (months)", 0, 12, 6)
s1, s2, s3, s4 = st.columns(4)
shortlist_util = s1.slider("Scenario A utilization (%)", 60, 98, 90)
avoid_util = s2.slider("Scenario B utilization (%)", 40, 95, 72)
avoid_disc = s3.slider("Scenario B rate discount (%)", 0, 20, 6)
discount_rate = s4.slider("Discount rate (%)", 4.0, 14.0, 8.0, 0.5)

def money(v, d=1):
    return f"{'-' if v < 0 else '+'}${abs(v):,.{d}f}M"


tight_wage = local_wage_k * (1 + wage_premium_pct / 100)
a_npv, a_ebitda, a_be = compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage, capex_m, ramp_months, discount_rate)
b_npv, b_ebitda, b_be = compute_lease_npv(avoid_util, avoid_disc, rev_per_sqft, lease_opex_sqft, headcount, local_wage_k, capex_m, ramp_months, discount_rate)
r = st.columns(4)
r[0].markdown(card("Scenario A: 10-year NPV", money(a_npv), f"{money(a_ebitda, 2)}/yr steady EBITDA", TOP if a_npv >= 0 else AHEAD), unsafe_allow_html=True)
def be_fmt(v):
    return f"{v:.0f}%" if v <= 100 else "Not reachable"


r[1].markdown(card("Scenario A: break-even utilization", be_fmt(a_be), f"vs. {shortlist_util}% assumed" if a_be <= 100 else "Variable costs exceed revenue at these inputs"), unsafe_allow_html=True)
r[2].markdown(card("Scenario B: 10-year NPV", money(b_npv), f"{money(b_ebitda, 2)}/yr steady EBITDA", TOP if b_npv >= 0 else AHEAD), unsafe_allow_html=True)
r[3].markdown(card("Scenario B: break-even utilization", be_fmt(b_be), f"vs. {avoid_util}% assumed" if b_be <= 100 else "Variable costs exceed revenue at these inputs"), unsafe_allow_html=True)

base = a_npv
levers = [
    ("Utilization ±10 pts", lambda d: compute_lease_npv(min(100, max(1, shortlist_util + 10 * d)), 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage, capex_m, ramp_months, discount_rate)[0]),
    ("Revenue rate ±20%", lambda d: compute_lease_npv(shortlist_util, 0.0, rev_per_sqft * (1 + 0.2 * d), lease_opex_sqft, headcount, tight_wage, capex_m, ramp_months, discount_rate)[0]),
    ("Rent + fixed costs ±20%", lambda d: compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft * (1 - 0.2 * d), headcount, tight_wage, capex_m, ramp_months, discount_rate)[0]),
    ("Wage ±20%", lambda d: compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage * (1 - 0.2 * d), capex_m, ramp_months, discount_rate)[0]),
    ("Fit-out ±20%", lambda d: compute_lease_npv(shortlist_util, 0.0, rev_per_sqft, lease_opex_sqft, headcount, tight_wage, capex_m * (1 - 0.2 * d), ramp_months, discount_rate)[0]),
]
tor = pd.DataFrame([(n, f(-1) - base, f(1) - base) for n, f in levers], columns=["lever", "a", "b"])
tor["low"], tor["high"] = tor[["a", "b"]].min(axis=1), tor[["a", "b"]].max(axis=1)
tor["span"] = tor["high"] - tor["low"]
tor = tor.sort_values("span")
figt = go.Figure()
figt.add_trace(go.Bar(y=tor["lever"], x=tor["low"], orientation="h", name="Lowers NPV", marker_color=AHEAD,
                      hovertemplate="%{y}: %{x:+.2f}M<extra></extra>"))
figt.add_trace(go.Bar(y=tor["lever"], x=tor["high"], orientation="h", name="Raises NPV", marker_color=TOP,
                      hovertemplate="%{y}: %{x:+.2f}M<extra></extra>"))
figt.update_layout(barmode="overlay", legend=dict(y=1.2))
figt.update_xaxes(title="Change in Scenario A NPV ($M)")
st.markdown("**Which assumption moves the answer most** (Scenario A)")
figt = chart_style(figt, 300)
figt.update_layout(margin=dict(l=10, r=10, t=50, b=10))
st.plotly_chart(figt, width="stretch")
st.caption("Illustrative only: public freight and BLS data carry no local rent, vacancy or lease terms. Replace inputs with broker quotes.")

# ---------------------------------------------------------------------------
# 6. METHOD
# ---------------------------------------------------------------------------
with st.expander("How these numbers are built"):
    st.markdown(
        "- **Log points:** 100 × ln(end ÷ start). Close to a percent change for small moves, symmetric for gains and losses.\n"
        "- **Hiring vs. freight gap:** freight log-point change minus logistics job log-point change. Negative = hiring grew faster.\n"
        "- **Warehousable freight:** FAF5 inbound tons excluding bulk that doesn't pass through a warehouse.\n"
        "- **Inbound:** domestic freight arriving from another zone plus all imports (local flows optional).\n"
        "- **Jobs and pay:** BLS QCEW private NAICS 484/493, counties published in both years, CPI-U adjusted.\n"
        "- **Carriers:** active authorized for-hire carriers, FMCSA Motor Carrier Census.\n"
        "- **Limits:** FAF zones are metro-wide, not submarkets; FAF 2024 is provisional; refrigerated warehousing jobs are often suppressed."
    )
    st.caption("All figures computed live by Question/analytics_core.py.")
