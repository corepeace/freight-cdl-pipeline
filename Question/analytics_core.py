"""
analytics_core.py
--------------------------------------------------------------------
Single source of truth for live MySQL extraction, canonical balanced
county panel metrics, Hiring vs. Freight Gap calculations, real CPI-U
wage deflation, and FMCSA / 6-digit warehousing signals.

Shared across all Question/ scripts and dashboard_app.py so SQL, static
charts, and interactive screens always report identical numbers.
"""

import os
import warnings
from pathlib import Path

import numpy as np
import pandas as pd


GREEN = "#1B7837"   # Closest to freight / Selective entry
RED = "#C0392B"     # Hiring ran furthest ahead of freight
BLUE = "#2563EB"    # Small / specialized above-parity markets
AMBER = "#D97706"   # Moderate / watch
SLATE = "#475569"   # Neutral / loose labor
GRAY = "#CBD5E1"    # Background / non-Top-N metros


REPO_ROOT = Path(__file__).resolve().parent.parent

# File mode: the same tables, read from the CSVs committed to the repo.
# Each entry mirrors one SQL query below (same columns, same filters).
CSV_TABLES = {
    "faf": ("FAF_BTS/fact_faf_2018_2024.csv",
            ["dms_dest", "sctg2", "dms_mode", "flow_type", "is_interzone", "year",
             "tons_thousand", "value_million", "is_preliminary"]),
    "qcew": ("QCEW/fact_qcew_2018_2025.csv",
             ["area_fips", "own_code", "industry_code", "year",
              "annual_avg_estabs", "annual_avg_emplvl", "total_annual_wages", "avg_annual_pay",
              "is_suppressed", "emp_bal_2024", "wages_bal_2024", "is_bal_2024",
              "emp_bal_2025", "wages_bal_2025", "is_bal_2025", "is_naics22_jump"]),
    "crosswalk": ("CrossWalk/xwalk_region_county.csv", ["area_fips", "faf_region_id"]),
    "regions": ("FAF_BTS/dim_faf_region.csv", ["faf_region_id", "faf_region_name_short", "faf_region_name"]),
    "sctg": ("FAF_BTS/dim_sctg.csv", ["sctg2", "commodity_title", "storage_class"]),
    "cpi": ("QCEW/dim_cpi.csv", ["year", "cpi_u"]),
    "fmcsa": ("QCEW/fact_fmcsa_county.csv", None),
    "counties": ("QCEW/dim_county.csv", ["area_fips", "area_title", "state_name"]),
}
TEXT_COLS = {"dms_dest", "sctg2", "dms_mode", "flow_type", "area_fips", "industry_code", "faf_region_id"}


def data_source() -> str:
    """'files' reads the repo CSVs; anything else reads MySQL. Set with the DATA_SOURCE env var."""
    return os.getenv("DATA_SOURCE", "mysql").strip().lower()


def _load_raw_from_files() -> dict:
    raw = {}
    for name, (rel, cols) in CSV_TABLES.items():
        df = pd.read_csv(REPO_ROOT / rel, dtype={c: str for c in TEXT_COLS})
        if cols:
            df = df[cols]
        raw[name] = df
    raw["qcew"] = raw["qcew"][raw["qcew"]["own_code"] == 5].reset_index(drop=True)
    raw["cpi"] = raw["cpi"].sort_values("year").reset_index(drop=True)
    return raw


def load_warehouse_tables():
    """Load all normalized tables once, from MySQL (default) or the repo CSVs (DATA_SOURCE=files)."""
    if data_source() == "files":
        raw = _load_raw_from_files()
    else:
        raw = _load_raw_from_mysql()
    return _prepare_tables(raw)


def _load_raw_from_mysql() -> dict:
    """Load all normalized tables from Azure / Aiven MySQL via pure-Python PyMySQL."""
    from db_conn import get_connection  # only needed for the MySQL path

    queries = {
        "faf": (
            "SELECT dms_dest, sctg2, dms_mode, flow_type, is_interzone, year, "
            "tons_thousand, value_million, is_preliminary FROM fact_faf"
        ),
        "qcew": (
            "SELECT area_fips, own_code, industry_code, year, "
            "annual_avg_estabs, annual_avg_emplvl, total_annual_wages, avg_annual_pay, "
            "is_suppressed, emp_bal_2024, wages_bal_2024, is_bal_2024, "
            "emp_bal_2025, wages_bal_2025, is_bal_2025, is_naics22_jump "
            "FROM fact_qcew WHERE own_code = 5"
        ),
        "crosswalk": "SELECT area_fips, faf_region_id FROM xwalk_region_county",
        "regions": "SELECT faf_region_id, faf_region_name_short, faf_region_name FROM dim_faf_region",
        "sctg": "SELECT sctg2, commodity_title, storage_class FROM dim_sctg",
        "cpi": "SELECT year, cpi_u FROM dim_cpi ORDER BY year",
        "fmcsa": "SELECT * FROM fact_fmcsa_county",
        "counties": "SELECT area_fips, area_title, state_name FROM dim_county",
    }
    conn = get_connection()
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*SQLAlchemy connectable.*", category=UserWarning)
            raw = {name: pd.read_sql(sql, conn) for name, sql in queries.items()}
    finally:
        conn.close()

    return raw


def _prepare_tables(raw: dict) -> dict:
    """Same clean-up for both sources: zero-padded codes, zone keys, metro flag."""
    faf = raw["faf"]
    qcew = raw["qcew"]
    crosswalk = raw["crosswalk"]
    regions = raw["regions"]
    sctg = raw["sctg"]
    cpi = raw["cpi"]
    fmcsa = raw["fmcsa"]
    counties = raw["counties"]

    faf["faf_zone"] = faf["dms_dest"].astype(str).str.zfill(3)
    faf["sctg2"] = faf["sctg2"].astype(str).str.zfill(2)
    faf["dms_mode"] = faf["dms_mode"].astype(str).str.strip()
    qcew["area_fips"] = qcew["area_fips"].astype(str).str.zfill(5)
    qcew["industry_code"] = qcew["industry_code"].astype(str).str.strip()
    crosswalk["area_fips"] = crosswalk["area_fips"].astype(str).str.zfill(5)
    crosswalk["faf_zone"] = crosswalk["faf_region_id"].astype(str).str.zfill(3)
    regions["faf_zone"] = regions["faf_region_id"].astype(str).str.zfill(3)
    regions["is_metro"] = (
        regions["faf_region_name"].str.contains("CFS Area", case=False, na=False)
        & ~regions["faf_region_name"].str.startswith("Remainder of", na=False)
    )
    sctg["sctg2"] = sctg["sctg2"].astype(str).str.zfill(2)
    fmcsa["area_fips"] = fmcsa["area_fips"].astype(str).str.zfill(5)
    counties["area_fips"] = counties["area_fips"].astype(str).str.zfill(5)

    return {
        "faf": faf,
        "qcew": qcew,
        "crosswalk": crosswalk,
        "regions": regions,
        "sctg": sctg,
        "cpi": cpi,
        "fmcsa": fmcsa,
        "counties": counties,
    }


def compute_metro_panel(
    tables: dict,
    start_yr: int = 2018,
    end_yr: int = 2024,
    industries: tuple = ("484", "493"),
    modes: tuple = ("1", "2", "5"),
    warehousable_only: bool = True,
    interzone_only: bool = True,
    include_export_staging: bool = False,
    min_coverage_pct: float = 80.0,
    top_n: int = 15,
    shortlist_k: int = 5,
):
    """Compute canonical metro metrics, U.S. benchmarks, and county rollups."""
    faf = tables["faf"]
    qcew = tables["qcew"]
    xwalk = tables["crosswalk"]
    regions = tables["regions"]
    sctg = tables["sctg"]
    cpi_map = tables["cpi"].set_index("year")["cpi_u"].to_dict()
    fmcsa = tables["fmcsa"]

    # 1. Freight aggregation
    # Inbound = domestic inter-zone + ALL foreign imports arriving at gateways
    # (same-zone imports like LA, Northern NJ, Houston have orig==dest).
    f_sub = faf[faf["year"].isin([start_yr, end_yr]) & faf["dms_mode"].isin(modes)].copy()
    if interzone_only:
        inbound_mask = ((f_sub["flow_type"] == "domestic") & (f_sub["is_interzone"] == 1)) | (
            f_sub["flow_type"] == "import"
        )
    else:
        inbound_mask = f_sub["flow_type"].isin(["domestic", "import"])
    if include_export_staging:
        inbound_mask = inbound_mask | (f_sub["flow_type"] == "export_staging")
    f_sub = f_sub[inbound_mask].copy()

    f_sub = f_sub.merge(sctg[["sctg2", "storage_class"]], on="sctg2", how="left")
    if warehousable_only:
        f_sub = f_sub[f_sub["storage_class"] != "Bulk (non-warehouse)"]

    freight = (
        f_sub.groupby(["faf_zone", "year"], as_index=False)[["tons_thousand", "value_million"]]
        .sum()
        .rename(columns={"tons_thousand": "tons_k", "value_million": "val_m"})
    )

    # Also compute truck-only vs rail+intermodal breakdown at end_yr for transparency
    f_end_mode = f_sub[f_sub["year"] == end_yr].copy()
    mode_split = (
        f_end_mode.assign(
            mode_grp=np.where(f_end_mode["dms_mode"] == "1", "truck_tons_k", "rail_intermodal_tons_k")
        )
        .pivot_table(index="faf_zone", columns="mode_grp", values="tons_thousand", aggfunc="sum", fill_value=0.0)
    )
    for col in ("truck_tons_k", "rail_intermodal_tons_k"):
        if col not in mode_split.columns:
            mode_split[col] = 0.0

    # 2. Canonical balanced labor panel
    q_sub = qcew[qcew["industry_code"].isin(industries)].copy()

    # Use pre-computed canonical balanced columns when window matches 2018-2024 (or 2018-2025)
    if start_yr == 2018 and end_yr == 2024:
        q_bal = q_sub[(q_sub["year"].isin([2018, 2024])) & (q_sub["is_bal_2024"] == 1)].copy()
        q_bal["emp_use"] = q_bal["emp_bal_2024"]
        q_bal["wage_use"] = q_bal["wages_bal_2024"]
        kept_idx = set(q_bal[["area_fips", "industry_code"]].itertuples(index=False, name=None))
    else:
        yrs = list(range(start_yr, end_yr + 1))
        q_win = q_sub[q_sub["year"].isin(yrs)]
        emp_p = q_win.pivot_table(index=["area_fips", "industry_code"], columns="year", values="annual_avg_emplvl", aggfunc="first").reindex(columns=yrs)
        wage_p = q_win.pivot_table(index=["area_fips", "industry_code"], columns="year", values="total_annual_wages", aggfunc="first").reindex(columns=yrs)
        max_gaps = min(2, max(0, len(yrs) - 2))
        ok = emp_p[start_yr].notna() & emp_p[end_yr].notna() & (emp_p.isna().sum(axis=1) <= max_gaps)
        emp_fill = emp_p.interpolate(axis=1, limit=2, limit_area="inside").loc[ok]
        wage_fill = wage_p.interpolate(axis=1, limit=2, limit_area="inside").reindex(emp_fill.index)
        q_bal = pd.concat([emp_fill.stack().rename("emp_use"), wage_fill.stack().rename("wage_use")], axis=1).reset_index()
        q_bal = q_bal[q_bal["year"].isin([start_yr, end_yr])].copy()
        kept_idx = set(emp_fill.index)

    q_bal = q_bal.merge(xwalk[["area_fips", "faf_zone"]], on="area_fips", how="left", validate="many_to_one")
    labor = q_bal.groupby(["faf_zone", "year"], as_index=False)[["emp_use", "wage_use"]].sum()

    # Coverage audit on end_yr establishments
    est_end = q_sub[q_sub["year"] == end_yr].merge(xwalk[["area_fips", "faf_zone"]], on="area_fips", how="left")
    est_end["kept"] = est_end.set_index(["area_fips", "industry_code"]).index.isin(kept_idx)
    coverage = (
        est_end[est_end["kept"]].groupby("faf_zone")["annual_avg_estabs"].sum()
        / est_end.groupby("faf_zone")["annual_avg_estabs"].sum()
        * 100.0
    )

    # 3. 6-digit refrigerated warehousing (493120) w/ county reporting coverage,
    # technical/trade schools (611519), & FMCSA for-hire carrier context
    q_cold_all = qcew[(qcew["year"] == end_yr) & (qcew["industry_code"] == "493120")].merge(
        xwalk[["area_fips", "faf_zone"]], on="area_fips", how="left"
    )
    q_cold_rep = q_cold_all[(q_cold_all["is_suppressed"] == 0) & q_cold_all["annual_avg_emplvl"].notna()]
    cold_emp_series = q_cold_rep.groupby("faf_zone")["annual_avg_emplvl"].sum()
    cold_rep_cnt = q_cold_rep.groupby("faf_zone")["area_fips"].nunique()
    zone_total_cnt = xwalk.groupby("faf_zone")["area_fips"].nunique()
    naics22_jump_cnt = (
        q_sub[(q_sub["year"] == end_yr) & (q_sub["is_naics22_jump"] == 1)]
        .merge(xwalk[["area_fips", "faf_zone"]], on="area_fips", how="left")
        .groupby("faf_zone")["area_fips"]
        .nunique()
    )

    q_schools = (
        qcew[(qcew["year"] == end_yr) & (qcew["industry_code"] == "611519")]
        .merge(xwalk[["area_fips", "faf_zone"]], on="area_fips", how="left")
        .groupby("faf_zone")["annual_avg_estabs"].sum()
    )
    fmcsa_zone = (
        fmcsa.merge(xwalk[["area_fips", "faf_zone"]], on="area_fips", how="left")
        .groupby("faf_zone", as_index=True)[
            ["forhire_carriers", "owner_op_carriers", "fmcsa_drivers", "fmcsa_cdl_drivers", "new_carriers_2024"]
        ]
        .sum()
    )

    # 4. Panel & U.S. benchmarks
    panel = freight.merge(labor, on=["faf_zone", "year"], how="inner")
    cpi_start = float(cpi_map[start_yr])
    cpi_end = float(cpi_map[end_yr])
    cpi_ratio = cpi_end / cpi_start

    us = panel.groupby("year")[["tons_k", "val_m", "emp_use", "wage_use"]].sum()
    us_tons_log = float(np.log(us.loc[end_yr, "tons_k"] / us.loc[start_yr, "tons_k"]) * 100.0)
    us_emp_log = float(np.log(us.loc[end_yr, "emp_use"] / us.loc[start_yr, "emp_use"]) * 100.0)
    us_gap_log = us_tons_log - us_emp_log

    us_tons_pct = float((us.loc[end_yr, "tons_k"] / us.loc[start_yr, "tons_k"] - 1.0) * 100.0)
    us_val_pct = float((us.loc[end_yr, "val_m"] / us.loc[start_yr, "val_m"] - 1.0) * 100.0)
    us_emp_pct = float((us.loc[end_yr, "emp_use"] / us.loc[start_yr, "emp_use"] - 1.0) * 100.0)

    us_tpw_chg = float(
        ((us.loc[end_yr, "tons_k"] / us.loc[end_yr, "emp_use"])
         / (us.loc[start_yr, "tons_k"] / us.loc[start_yr, "emp_use"]) - 1.0) * 100.0
    )
    us_real_pay_chg = float(
        ((us.loc[end_yr, "wage_use"] / us.loc[end_yr, "emp_use"])
         / ((us.loc[start_yr, "wage_use"] / us.loc[start_yr, "emp_use"]) * cpi_ratio) - 1.0) * 100.0
    )

    s_df = panel[panel["year"] == start_yr].set_index("faf_zone")
    e_df = panel[panel["year"] == end_yr].set_index("faf_zone")
    reg_idx = regions.set_index("faf_zone")

    df = pd.DataFrame(index=e_df.index)
    df["faf_name"] = df.index.map(reg_idx["faf_region_name_short"])
    df["faf_full"] = df.index.map(reg_idx["faf_region_name"])
    df["is_metro"] = reg_idx["is_metro"].reindex(df.index).fillna(False).astype(bool)

    df["tons_k_start"] = s_df["tons_k"]
    df["tons_k_end"] = e_df["tons_k"]
    df["val_m_end"] = e_df["val_m"]
    df["emp_start"] = s_df["emp_use"]
    df["emp_end"] = e_df["emp_use"]
    df["avg_pay_start"] = s_df["wage_use"] / s_df["emp_use"]
    df["avg_pay_end"] = e_df["wage_use"] / e_df["emp_use"]
    df["tons_per_worker_start"] = df["tons_k_start"] * 1000.0 / df["emp_start"]
    df["tons_per_worker_end"] = df["tons_k_end"] * 1000.0 / df["emp_end"]

    # Growth metrics: both symmetric log points (primary) & simple % (transparent hover)
    df["tons_log_pct"] = np.log(df["tons_k_end"] / df["tons_k_start"]) * 100.0
    df["emp_log_pct"] = np.log(df["emp_end"] / df["emp_start"]) * 100.0
    df["gap_log_pts"] = df["tons_log_pct"] - df["emp_log_pct"]

    df["tons_growth_pct"] = (df["tons_k_end"] / df["tons_k_start"] - 1.0) * 100.0
    df["emp_growth_pct"] = (df["emp_end"] / df["emp_start"] - 1.0) * 100.0
    df["val_growth_pct"] = (e_df["val_m"] / s_df["val_m"] - 1.0) * 100.0
    df["gap_pct_pts"] = df["tons_growth_pct"] - df["emp_growth_pct"]

    df["tons_per_worker_chg_pct"] = (df["tons_per_worker_end"] / df["tons_per_worker_start"] - 1.0) * 100.0
    df["real_pay_growth_pct"] = (df["avg_pay_end"] / (df["avg_pay_start"] * cpi_ratio) - 1.0) * 100.0
    df["coverage_pct"] = coverage.reindex(df.index).fillna(0.0)

    df = df.join(mode_split, how="left")
    df["rail_intermodal_share_pct"] = np.where(
        df["tons_k_end"] > 0, df["rail_intermodal_tons_k"] / df["tons_k_end"] * 100.0, 0.0
    )
    df["cold_wh_emp"] = cold_emp_series.reindex(df.index).fillna(0.0)
    df["cold_wh_rep_counties"] = cold_rep_cnt.reindex(df.index).fillna(0).astype(int)
    df["zone_total_counties"] = zone_total_cnt.reindex(df.index).fillna(0).astype(int)
    df["naics22_jump_counties"] = naics22_jump_cnt.reindex(df.index).fillna(0).astype(int)
    df["trade_school_sites"] = q_schools.reindex(df.index).fillna(0.0)
    df = df.join(fmcsa_zone, how="left")

    metros = df[df["is_metro"] & (df["coverage_pct"] >= min_coverage_pct)].copy()
    metros = metros.replace([np.inf, -np.inf], np.nan).dropna(subset=["gap_log_pts", "tons_k_end"])
    metros["tonnage_rank"] = metros["tons_k_end"].rank(ascending=False, method="first").astype(int)
    metros["is_top_n"] = metros["tonnage_rank"] <= top_n

    # Shortlist MUST beat national benchmark AND rank in Top K of Top N
    eligible = metros[metros["is_top_n"] & (metros["gap_log_pts"] >= us_gap_log)].sort_values(
        "gap_log_pts", ascending=False
    )
    shortlist_zones = set(eligible.head(shortlist_k).index)
    metros["is_shortlist"] = metros.index.isin(shortlist_zones)

    def _tier(r):
        if r["is_shortlist"]:
            return "Closest to freight (Shortlist)"
        if r["is_top_n"]:
            if r["gap_log_pts"] >= us_gap_log:
                return "Above U.S. benchmark (Selective)"
            return "Hiring far ahead of freight"
        if r["gap_log_pts"] > 0:
            return "Small hubs where freight grew faster"
        return "Other U.S. metros"

    metros["tier"] = metros.apply(_tier, axis=1)
    top_n_df = metros[metros["is_top_n"]].sort_values("gap_log_pts", ascending=False).copy()

    total_metro_tons = metros["tons_k_end"].sum()
    top_n_share = (top_n_df["tons_k_end"].sum() / total_metro_tons * 100.0) if total_metro_tons else 0.0

    # County-level table inside all metros (for drill-down map/tables)
    q_cnty = q_bal.copy()
    q_cnty_piv = q_cnty.pivot_table(
        index=["area_fips", "faf_zone"], columns="year", values=["emp_use", "wage_use"], aggfunc="sum"
    )
    cnty_df = pd.DataFrame(index=q_cnty_piv.index)
    cnty_df["emp_start"] = q_cnty_piv[("emp_use", start_yr)]
    cnty_df["emp_end"] = q_cnty_piv[("emp_use", end_yr)]
    cnty_df["pay_start"] = q_cnty_piv[("wage_use", start_yr)] / cnty_df["emp_start"]
    cnty_df["pay_end"] = q_cnty_piv[("wage_use", end_yr)] / cnty_df["emp_end"]
    cnty_df["emp_log_chg"] = np.log(cnty_df["emp_end"] / cnty_df["emp_start"]) * 100.0
    cnty_df["real_pay_chg_pct"] = (cnty_df["pay_end"] / (cnty_df["pay_start"] * cpi_ratio) - 1.0) * 100.0
    cnty_df = cnty_df.reset_index().merge(
        tables["fmcsa"], on="area_fips", how="left"
    )

    us_stats = {
        "start_yr": start_yr,
        "end_yr": end_yr,
        "us_tons_log": us_tons_log,
        "us_emp_log": us_emp_log,
        "us_gap_log": us_gap_log,
        "us_tons_pct": us_tons_pct,
        "us_val_pct": us_val_pct,
        "us_emp_pct": us_emp_pct,
        "us_tpw_chg": us_tpw_chg,
        "us_real_pay_chg": us_real_pay_chg,
        "cpi_ratio": cpi_ratio,
        "top_n_share": top_n_share,
        "metro_count": len(metros),
    }
    return metros.reset_index(), top_n_df.reset_index(), us_stats, cnty_df
