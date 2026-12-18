r"""
export_dashboard_data.py
--------------------------------------------------------------------
Writes the data contract that the executive dashboard reads.
The engine (Azure MySQL + Question/analytics_core.py) stays yours;
this script only calls it and saves the results to dashboard_data/.

Run from the repo root:   .\.venv\Scripts\python.exe .\export_dashboard_data.py
Then commit and push the dashboard_data/ folder.

Contract (keep column names stable; adding columns is fine):
  meta.json            build info, scope settings, U.S. benchmarks
  markets.csv          one row per FAF metro zone
  counties.csv         one row per county in a metro zone
  national_trend.csv   yearly index (2018 = 100) for tons and jobs
  sensitivity.csv      each market's gap under alternative settings
  facility_mix.csv     each market's share of inbound tons by storage class
"""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Question"))
from analytics_core import compute_metro_panel, load_warehouse_tables  # noqa: E402

OUT = ROOT / "dashboard_data"
START_YR, END_YR = 2018, 2024

# The dashboard's default view. Change here, never in the UI.
SETTINGS = dict(
    start_yr=START_YR,
    end_yr=END_YR,
    industries=("484", "493"),
    modes=("1", "2", "5"),
    warehousable_only=True,
    interzone_only=True,
    include_export_staging=False,
    min_coverage_pct=80.0,
    top_n=15,
    shortlist_k=5,
)


def inbound_mask(f: pd.DataFrame) -> pd.Series:
    """Same inbound rule as analytics_core: domestic inter-zone + all imports."""
    return ((f["flow_type"] == "domestic") & (f["is_interzone"] == 1)) | (f["flow_type"] == "import")


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


def main():
    OUT.mkdir(exist_ok=True)
    tables = load_warehouse_tables()

    # 1. Canonical metro panel (your engine)
    metros, top_n, us, cnty = compute_metro_panel(tables, **SETTINGS)

    # 2. markets.csv: metro zones only
    markets = metros[metros["is_metro"]].copy()
    keep = [
        "faf_zone", "faf_name", "tier", "tonnage_rank", "is_top_n", "is_shortlist",
        "tons_k_start", "tons_k_end", "val_m_end",
        "tons_log_pct", "emp_log_pct", "gap_log_pts",
        "emp_start", "emp_end", "avg_pay_end", "real_pay_growth_pct",
        "tons_per_worker_end", "tons_per_worker_chg_pct",
        "rail_intermodal_share_pct", "coverage_pct",
        "cold_wh_emp", "cold_wh_rep_counties", "zone_total_counties", "naics22_jump_counties",
        "trade_school_sites", "forhire_carriers", "owner_op_carriers", "new_carriers_2024",
    ]
    markets[keep].sort_values("tonnage_rank").to_csv(OUT / "markets.csv", index=False, float_format="%.6f")

    # 3. counties.csv: counties inside metro zones, with names
    names = tables["counties"][["area_fips", "area_title", "state_name"]]
    metro_zones = set(markets["faf_zone"])
    counties = cnty[cnty["faf_zone"].isin(metro_zones)].merge(names, on="area_fips", how="left")
    counties[[
        "area_fips", "area_title", "state_name", "faf_zone",
        "emp_start", "emp_end", "emp_log_chg", "pay_end", "real_pay_chg_pct",
        "forhire_carriers", "owner_op_carriers", "new_carriers_2024",
    ]].to_csv(OUT / "counties.csv", index=False, float_format="%.6f")

    # 4. national_trend.csv: one fixed balanced panel (is_bal_2024) for every year
    faf, sctg, q = tables["faf"], tables["sctg"], tables["qcew"]
    f = faf[inbound_mask(faf) & faf["dms_mode"].isin(SETTINGS["modes"])]
    f = f.merge(sctg[["sctg2", "storage_class"]], on="sctg2")
    f = f[f["storage_class"] != "Bulk (non-warehouse)"]
    tons = f.groupby("year")["tons_thousand"].sum()
    qb = q[(q["is_bal_2024"] == 1) & q["industry_code"].isin(["484", "493"])]
    jobs = qb.pivot_table(index="year", columns="industry_code", values="emp_bal_2024", aggfunc="sum")
    trend = pd.DataFrame({
        "warehousable_tons_k": tons,
        "trucking_jobs_484": jobs.get("484"),
        "warehousing_jobs_493": jobs.get("493"),
    }).loc[START_YR:END_YR]
    for col in list(trend.columns):
        trend[col + "_index"] = trend[col] / trend[col].iloc[0] * 100
    trend["is_preliminary"] = trend.index >= 2024  # FAF 2024 is provisional
    trend.reset_index().rename(columns={"index": "year"}).to_csv(OUT / "national_trend.csv", index=False, float_format="%.6f")

    # 5. sensitivity.csv: does the top tier hold under other settings?
    variants = {
        "default": {},
        "end_2023": {"end_yr": 2023},
        "truck_only": {"modes": ("1",)},
        "incl_intrazone": {"interzone_only": False},
    }
    rows = []
    for name, override in variants.items():
        _, t, u, _ = compute_metro_panel(tables, **{**SETTINGS, **override})
        for _, r in t.iterrows():
            rows.append({
                "variant": name, "faf_zone": r["faf_zone"], "faf_name": r["faf_name"],
                "gap_log_pts": r["gap_log_pts"], "tier": r["tier"],
                "us_gap_log": u["us_gap_log"],
            })
    pd.DataFrame(rows).to_csv(OUT / "sensitivity.csv", index=False, float_format="%.6f")

    # 6. facility_mix.csv: end-year inbound tons by storage class, metro zones
    fe = f[(f["year"] == END_YR) & f["faf_zone"].isin(metro_zones)]
    mix = fe.pivot_table(index="faf_zone", columns="storage_class", values="tons_thousand", aggfunc="sum").fillna(0)
    mix = mix.div(mix.sum(axis=1), axis=0) * 100
    mix.columns = [
        "share_pct_" + "_".join(
            c.lower().replace("&", "and").replace("/", " ").replace("-", " ")
            .replace("(", "").replace(")", "").split()
        )
        for c in mix.columns
    ]
    mix.reset_index().to_csv(OUT / "facility_mix.csv", index=False, float_format="%.6f")

    # 7. Settings switcher: run the engine once per combination of settings.
    #    The dashboard only switches between these results; it never recomputes.
    sc_markets, sc_meta = [], []
    for end_yr in (2023, 2024):
        for mode_key, modes in (("all", ("1", "2", "5")), ("truck", ("1",))):
            for local_key, interzone in (("excl", True), ("incl", False)):
                for top_n_val in (10, 15, 20):
                    sid = f"e{end_yr}_{mode_key}_{local_key}_{top_n_val}"
                    run = {**SETTINGS, "end_yr": end_yr, "modes": modes, "interzone_only": interzone, "top_n": top_n_val}
                    m_all, _, u, _ = compute_metro_panel(tables, **run)
                    mm = m_all[m_all["is_metro"]].copy()
                    mm.insert(0, "scenario", sid)
                    sc_markets.append(mm[["scenario"] + keep])
                    top = mm[mm["is_top_n"]]
                    sc_meta.append({
                        "scenario": sid, "end_yr": end_yr, "modes": mode_key, "local_flows": local_key, "top_n": top_n_val,
                        "us_tons_log": u["us_tons_log"], "us_emp_log": u["us_emp_log"], "us_gap_log": u["us_gap_log"],
                        "top_n_share": u["top_n_share"],
                        "top_tier_count": int((top["gap_log_pts"] > u["us_gap_log"]).sum()),
                    })
    pd.concat(sc_markets).to_csv(OUT / "scenarios_markets.csv", index=False, float_format="%.6f")
    pd.DataFrame(sc_meta).to_csv(OUT / "scenarios_meta.csv", index=False, float_format="%.6f")

    # 8. meta.json
    meta = {
        "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": git_commit(),
        "settings": {k: list(v) if isinstance(v, tuple) else v for k, v in SETTINGS.items()},
        "inbound_rule": "domestic inter-zone + all imports; bulk SCTG excluded",
        "us": {
            k: (round(float(v), 3) if isinstance(v, (int, float, np.floating, np.integer)) else v)
            for k, v in us.items()
        },
        "sources": [
            "BTS FAF5.7.1 (2018-2024; 2024 provisional)",
            "BLS QCEW private, NAICS 484/493 (balanced county panel)",
            "BLS CPI-U",
            "DOT FMCSA Motor Carrier Census (for-hire, active)",
        ],
    }
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"Wrote {len(list(OUT.iterdir()))} files to {OUT}")
    print(f"U.S. gap {us['us_gap_log']:+.1f} log pts | {len(markets)} metro zones | {len(counties)} counties")


if __name__ == "__main__":
    main()
