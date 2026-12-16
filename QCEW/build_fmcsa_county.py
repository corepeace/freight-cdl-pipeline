"""
build_fmcsa_county.py
--------------------------------------------------------------------
Queries DOT/FMCSA Motor Carrier Census via the Socrata SoQL API
(data.transportation.gov/resource/az4n-8mr2.csv) using server-side
GROUP BY aggregations by (phy_state, phy_cnty), then joins and cleans
in Pandas to produce a compact county-level table (~3,100 rows, <0.2 MB)
for Azure MySQL.

Captures:
  - active_carriers       (all active US carriers, incl. owner-operators)
  - owner_op_carriers     (single-truck carriers, power_units = 1)
  - total_power_units, fmcsa_drivers, fmcsa_cdl_drivers
  - new_carriers_2023, new_carriers_2024, new_carriers_2025
  - cold_food_carriers, intermodal_carriers
"""

import io
from pathlib import Path

import pandas as pd
import requests

OUT_DIR = Path(__file__).resolve().parent
FMCSA_API = "https://data.transportation.gov/resource/az4n-8mr2.csv"
HEADERS = {"User-Agent": "FreightLaborPipeline/2.0"}

STATE_TO_FIPS = {
    "AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08",
    "CT": "09", "DE": "10", "DC": "11", "FL": "12", "GA": "13", "HI": "15",
    "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21",
    "LA": "22", "ME": "23", "MD": "24", "MA": "25", "MI": "26", "MN": "27",
    "MS": "28", "MO": "29", "MT": "30", "NE": "31", "NV": "32", "NH": "33",
    "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39",
    "OK": "40", "OR": "41", "PA": "42", "RI": "44", "SC": "45", "SD": "46",
    "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53",
    "WV": "54", "WI": "55", "WY": "56",
}


def query_soql(select_clause: str, where_clause: str) -> pd.DataFrame:
    resp = requests.get(
        FMCSA_API,
        params={
            "$select": select_clause,
            "$where": where_clause,
            "$group": "phy_state,phy_cnty",
            "$limit": 10000,
        },
        headers=HEADERS,
        timeout=60,
    )
    resp.raise_for_status()
    return pd.read_csv(io.StringIO(resp.text), dtype=str)


def to_area_fips(df: pd.DataFrame) -> pd.DataFrame:
    sub = df[df["phy_state"].isin(STATE_TO_FIPS) & df["phy_cnty"].notna()].copy()
    sub["cnty_num"] = pd.to_numeric(sub["phy_cnty"], errors="coerce")
    sub = sub.dropna(subset=["cnty_num"]).copy()
    sub["area_fips"] = (
        sub["phy_state"].map(STATE_TO_FIPS)
        + sub["cnty_num"].astype(int).astype(str).str.zfill(3)
    )
    return sub.drop(columns=["phy_state", "phy_cnty", "cnty_num"])


def main():
    dim_county = pd.read_csv(OUT_DIR / "dim_county.csv", dtype={"area_fips": str})
    valid_fips = set(dim_county["area_fips"].str.zfill(5))

    base_where = "status_code='A' AND phy_country='US'"
    print("1. Querying FMCSA active carriers & drivers by county...")
    base = to_area_fips(
        query_soql(
            "phy_state,phy_cnty,count(*) as active_carriers,"
            "sum(power_units::number) as total_power_units,"
            "sum(total_drivers::number) as fmcsa_drivers,"
            "sum(total_cdl::number) as fmcsa_cdl_drivers",
            base_where,
        )
    )

    slices = [
        ("owner_op_carriers", f"{base_where} AND power_units='1'"),
        ("new_carriers_2023", f"{base_where} AND add_date >= '20230101' AND add_date < '20240101'"),
        ("new_carriers_2024", f"{base_where} AND add_date >= '20240101' AND add_date < '20250101'"),
        ("new_carriers_2025", f"{base_where} AND add_date >= '20250101'"),
        ("cold_food_carriers", f"{base_where} AND crgo_coldfood='X'"),
        ("intermodal_carriers", f"{base_where} AND crgo_intermodal='X'"),
    ]

    merged = base.copy()
    for col_name, where_expr in slices:
        print(f"   Fetching {col_name}...")
        sl = to_area_fips(query_soql(f"phy_state,phy_cnty,count(*) as {col_name}", where_expr))
        sl = sl.groupby("area_fips", as_index=False)[col_name].apply(
            lambda s: pd.to_numeric(s, errors="coerce").fillna(0).sum()
        )
        merged = merged.merge(sl, on="area_fips", how="left")

    num_cols = [c for c in merged.columns if c != "area_fips"]
    for c in num_cols:
        merged[c] = pd.to_numeric(merged[c], errors="coerce").fillna(0).astype(int)

    merged = (
        merged[merged["area_fips"].isin(valid_fips)]
        .groupby("area_fips", as_index=False)[num_cols]
        .sum()
        .sort_values("area_fips")
        .reset_index(drop=True)
    )

    out_path = OUT_DIR / "fact_fmcsa_county.csv"
    merged.to_csv(out_path, index=False)
    print(
        f"2. Wrote {out_path.name}: {len(merged):,} counties, "
        f"{merged['active_carriers'].sum():,} active carriers, "
        f"{merged['owner_op_carriers'].sum():,} owner-ops ({out_path.stat().st_size / 1024:.1f} KB)"
    )


if __name__ == "__main__":
    main()
