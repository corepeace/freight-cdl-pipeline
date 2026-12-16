"""
build_qcew_enterprise.py
--------------------------------------------------------------------
Fetches 2018-2025 BLS QCEW county slices via the official BLS API and
annual BLS CPI-U inflation averages, cleans suppression ('N' -> NaN),
computes the canonical balanced panel (with bounded <=2-yr interior
interpolation) once in Pandas, and writes compact, warehouse-ready CSVs
to keep Azure MySQL storage lean.

Industries pulled (private sector own_code=5):
  - 484    Truck Transportation                 (agglvl_code=75)
  - 493    Warehousing & Storage                (agglvl_code=75)
  - 493110 General Warehousing & Storage        (agglvl_code=78)
  - 493120 Refrigerated Warehousing & Storage   (agglvl_code=78)
  - 561320 Temporary Help Services              (agglvl_code=78)
  - 611519 Other Technical & Trade Schools      (agglvl_code=78)
"""

import io
from pathlib import Path

import numpy as np
import pandas as pd
import requests

OUT_DIR = Path(__file__).resolve().parent
YEARS = list(range(2018, 2026))
INDUSTRY_AGGLVL = {
    "484": "75",
    "493": "75",
    "493110": "78",
    "493120": "78",
    "561320": "78",
    "611519": "78",
}
HEADERS = {"User-Agent": "FreightLaborPipeline/2.0 (Enterprise ETL)"}


def fetch_qcew_slice(year: int, industry: str, agglvl: str) -> pd.DataFrame:
    url = f"https://data.bls.gov/cew/data/api/{year}/a/industry/{industry}.csv"
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    df = pd.read_csv(
        io.StringIO(resp.text),
        dtype={
            "area_fips": str,
            "own_code": str,
            "industry_code": str,
            "agglvl_code": str,
            "disclosure_code": str,
        },
    )
    df = df[(df["own_code"] == "5") & (df["agglvl_code"] == agglvl)].copy()
    return df


def fetch_cpi_annual() -> pd.DataFrame:
    url = (
        "https://api.bls.gov/publicAPI/v2/timeseries/data/"
        "CUUR0000SA0?startyear=2018&endyear=2025"
    )
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    rows = resp.json()["Results"]["series"][0]["data"]
    cpi_df = pd.DataFrame(rows)
    cpi_df["year"] = cpi_df["year"].astype(int)
    cpi_df["value_num"] = pd.to_numeric(cpi_df["value"], errors="coerce")
    # Prefer official M13 annual average if present; otherwise average M01-M12
    m13 = cpi_df[cpi_df["period"] == "M13"][["year", "value_num"]].dropna()
    monthly = (
        cpi_df[cpi_df["period"].str.startswith("M") & (cpi_df["period"] != "M13")]
        .dropna(subset=["value_num"])
        .groupby("year", as_index=False)["value_num"]
        .mean()
    )
    merged = monthly.merge(m13, on="year", how="left", suffixes=("_avg", "_m13"))
    merged["cpi_u"] = merged["value_num_m13"].fillna(merged["value_num_avg"]).round(3)
    return merged[["year", "cpi_u"]].sort_values("year").reset_index(drop=True)


def fetch_titles(name: str) -> pd.DataFrame:
    url = f"https://data.bls.gov/cew/doc/titles/{name}/{name}_titles.csv"
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    return pd.read_csv(io.StringIO(resp.text), dtype=str)


def compute_canonical_balanced(df: pd.DataFrame, start_yr: int, end_yr: int, prefix: str) -> pd.DataFrame:
    """Compute canonical balanced panel + bounded interpolation for (start_yr..end_yr)."""
    yrs = list(range(start_yr, end_yr + 1))
    sub = df[df["year"].isin(yrs)].copy()

    def _interp(col):
        wide = sub.pivot_table(
            index=["area_fips", "industry_code"],
            columns="year",
            values=col,
            aggfunc="first",
        ).reindex(columns=yrs)
        return wide.interpolate(axis=1, limit=2, limit_area="inside"), wide

    emp_fill, emp_raw = _interp("annual_avg_emplvl")
    wage_fill, _ = _interp("total_annual_wages")

    ok = (
        emp_raw[start_yr].notna()
        & emp_raw[end_yr].notna()
        & (emp_raw.isna().sum(axis=1) <= 2)
    )
    emp_s = emp_fill.loc[ok].stack().rename(f"emp_bal_{prefix}")
    wage_s = wage_fill.reindex(emp_fill.index).loc[ok].stack().rename(f"wages_bal_{prefix}")
    out = pd.concat([emp_s, wage_s], axis=1).reset_index()
    out[f"is_bal_{prefix}"] = 1
    return out


def main():
    print("1. Fetching BLS CPI-U annual averages (2018-2025)...")
    dim_cpi = fetch_cpi_annual()
    print(dim_cpi.to_string(index=False))

    print("\n2. Fetching BLS QCEW slices (2018-2025, 6 industries)...")
    frames = []
    for yr in YEARS:
        for ind, agg in INDUSTRY_AGGLVL.items():
            sl = fetch_qcew_slice(yr, ind, agg)
            frames.append(sl)
        print(f"  Year {yr} fetched.")

    raw = pd.concat(frames, ignore_index=True)
    raw["area_fips"] = raw["area_fips"].str.zfill(5)
    raw["year"] = raw["year"].astype(int)

    # Exclude statewide unclassified aggregates (xx999) & territories (72 PR, 78 VI)
    raw = raw[
        ~raw["area_fips"].str.endswith("999")
        & ~raw["area_fips"].str[:2].isin(["72", "78"])
    ].copy()

    num_cols = [
        "annual_avg_estabs",
        "annual_avg_emplvl",
        "total_annual_wages",
        "avg_annual_pay",
    ]
    for c in num_cols:
        raw[c] = pd.to_numeric(raw[c], errors="coerce")

    raw["is_suppressed"] = raw["disclosure_code"].eq("N").astype(int)
    raw.loc[raw["is_suppressed"] == 1, ["annual_avg_emplvl", "total_annual_wages", "avg_annual_pay"]] = np.nan

    keep = [
        "area_fips",
        "own_code",
        "industry_code",
        "year",
        "annual_avg_estabs",
        "annual_avg_emplvl",
        "total_annual_wages",
        "avg_annual_pay",
        "is_suppressed",
    ]
    fact = raw[keep].drop_duplicates(subset=["area_fips", "own_code", "industry_code", "year"]).copy()
    fact["own_code"] = fact["own_code"].astype(int)

    print("\n3. Computing canonical balanced panels (2018-2024 & 2018-2025) in Pandas...")
    bal_24 = compute_canonical_balanced(fact, 2018, 2024, "2024")
    bal_25 = compute_canonical_balanced(fact, 2018, 2025, "2025")

    fact = fact.merge(bal_24, on=["area_fips", "industry_code", "year"], how="left")
    fact = fact.merge(bal_25, on=["area_fips", "industry_code", "year"], how="left")
    fact["is_bal_2024"] = fact["is_bal_2024"].fillna(0).astype(int)
    fact["is_bal_2025"] = fact["is_bal_2025"].fillna(0).astype(int)

    # Flag potential 2021->2022 NAICS coding jumps (>100% single-year employment swing)
    piv = fact.pivot_table(index=["area_fips", "industry_code"], columns="year", values="annual_avg_emplvl")
    if 2021 in piv.columns and 2022 in piv.columns:
        ratio = piv[2022] / piv[2021].replace(0, np.nan)
        jump_idx = ratio[(ratio > 2.0) | (ratio < 0.5)].index
        fact["is_naics22_jump"] = fact.set_index(["area_fips", "industry_code"]).index.isin(jump_idx).astype(int)
    else:
        fact["is_naics22_jump"] = 0

    print("\n4. Building dim_county and dim_naics...")
    area_titles = fetch_titles("area")
    area_titles["area_fips"] = area_titles["area_fips"].str.zfill(5)
    valid_fips = set(fact["area_fips"])
    dim_county = area_titles[area_titles["area_fips"].isin(valid_fips)].copy()
    # Split "Harris County, Texas" -> area_title, state_name
    parts = dim_county["area_title"].str.rsplit(",", n=1, expand=True)
    dim_county["state_name"] = parts[1].fillna("").str.strip() if parts.shape[1] > 1 else ""
    dim_county = dim_county[["area_fips", "area_title", "state_name"]].drop_duplicates("area_fips")

    ind_titles = fetch_titles("industry")
    dim_naics = ind_titles[ind_titles["industry_code"].isin(INDUSTRY_AGGLVL.keys())][
        ["industry_code", "industry_title"]
    ].drop_duplicates("industry_code")

    dim_cpi.to_csv(OUT_DIR / "dim_cpi.csv", index=False)
    dim_county.to_csv(OUT_DIR / "dim_county.csv", index=False)
    dim_naics.to_csv(OUT_DIR / "dim_naics.csv", index=False)
    fact.to_csv(OUT_DIR / "fact_qcew_2018_2025.csv", index=False)

    print(
        f"\nDone!\n"
        f"  dim_cpi.csv           : {len(dim_cpi):,} rows\n"
        f"  dim_county.csv        : {len(dim_county):,} rows\n"
        f"  dim_naics.csv         : {len(dim_naics):,} rows\n"
        f"  fact_qcew_2018_2025.csv: {len(fact):,} rows"
    )


if __name__ == "__main__":
    main()
