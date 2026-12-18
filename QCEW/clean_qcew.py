"""
clean_qcew.py
------------------------------------------------------------
Rebuilds the cleaned QCEW extract for the Freight–Labor Analytics Platform,
runnable locally in VS Code (no need to re-paste this chat's work).

What this does, step by step (matches the proposal's Section 4 strategy):
  1. Downloads NAICS 484 & 493 annual data directly from BLS's own API,
     for each year 2018-2023 (12 small files instead of the ~500MB
     national dumps).
  2. Validates structural consistency across years (same geography
     levels present in every year) BEFORE combining them.
  3. Filters to county-level rows (agglvl_code == 75) and private sector
     (own_code == 5).
  4. Fixes BLS's suppression quirk: disclosure_code == 'N' rows have
     their numeric measures replaced with NaN (not left as misleading 0),
     flagged with an is_suppressed column.
  5. Downloads and cleans the official BLS county (area) and industry
     title reference tables, scoped to just what's actually used.

Outputs (written next to this script):
  fact_qcew_2018_2023.csv
  dim_county.csv
  dim_naics.csv

Requirements:
  pip install pandas requests

Run:
  python clean_qcew.py
------------------------------------------------------------
"""

import os
import requests
import pandas as pd

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
YEARS = [2018, 2019, 2020, 2021, 2022, 2023]
INDUSTRIES = [484, 493]

HEADERS = {"User-Agent": "FreightLaborPipeline/1.0 (BLS QCEW ETL)"}


def download_industry_year(year: int, industry: int) -> pd.DataFrame:
    """Download one year's data for a single industry from the BLS API.

    The annual file covers all areas for the requested industry. Identifier
    columns are read as strings so leading zeroes in area FIPS codes survive.
    Raises ``requests.HTTPError`` for an unsuccessful API response.
    """
    url = f"https://data.bls.gov/cew/data/api/{year}/a/industry/{industry}.csv"
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    from io import StringIO
    df = pd.read_csv(
        StringIO(resp.text),
        dtype={"area_fips": str, "own_code": str, "industry_code": str,
               "agglvl_code": str, "disclosure_code": str},
    )
    print(f"  {year} / {industry}: {len(df)} rows")
    return df


def download_title_table(name: str) -> pd.DataFrame:
    """Download a BLS title reference table, such as ``area`` or ``industry``.

    All columns are read as strings to preserve identifier formatting.
    Raises ``requests.HTTPError`` for an unsuccessful response.
    """
    url = f"https://data.bls.gov/cew/doc/titles/{name}/{name}_titles.csv"
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    from io import StringIO
    return pd.read_csv(StringIO(resp.text), dtype=str)


def main():
    """Download, validate, clean, and write the project's QCEW CSV extracts."""
    print(
        "Step 1: downloading BLS industry slices "
        "(2018-2023, NAICS 484 & 493)..."
    )
    frames = []
    for year in YEARS:
        for industry in INDUSTRIES:
            frames.append(download_industry_year(year, industry))
    raw = pd.concat(frames, ignore_index=True)
    print(f"Total rows pulled: {len(raw)}")

    print("\nStep 2: validating structural consistency across years...")
    coverage = pd.crosstab(raw["year"], raw["agglvl_code"])
    print(coverage)
    # Report, but do not stop, if a geography level is absent from any year.
    missing_by_year = coverage.apply(lambda col: (col == 0).any(), axis=0)
    gaps = missing_by_year[missing_by_year].index.tolist()
    if gaps:
        print(
            f"  WARNING: agglvl_code(s) {gaps} are missing in at least one "
            "year. Inspect before trusting year-over-year comparisons."
        )
    else:
        print("  OK: every geography level present in every year.")

    print("\nStep 3: filtering to county-level, private-sector rows...")
    county = raw[(raw["agglvl_code"] == "75") &
                 (raw["own_code"] == "5")].copy()
    print(f"  {len(county)} rows after filtering (agglvl_code=75, own_code=5)")

    print("\nStep 4: fixing suppression (disclosure_code == 'N')...")
    measure_cols = [
        "annual_avg_estabs", "annual_avg_emplvl", "total_annual_wages",
        "taxable_annual_wages", "annual_contributions",
        "annual_avg_wkly_wage", "avg_annual_pay",
    ]
    fact_qcew = county[["area_fips", "own_code", "industry_code", "year"]
                       + measure_cols + ["disclosure_code"]].copy()
    # BLS uses "N" for suppressed values; replace measures rather than
    # treating the zero-like placeholders as observed values.
    suppressed_mask = fact_qcew["disclosure_code"] == "N"
    for col in measure_cols:
        fact_qcew.loc[suppressed_mask, col] = pd.NA
    fact_qcew = fact_qcew.rename(columns={"disclosure_code": "is_suppressed"})
    fact_qcew["is_suppressed"] = fact_qcew["is_suppressed"] == "N"

    supp_rate = fact_qcew.groupby(["year", "industry_code"])[
        "is_suppressed"].mean()
    print("  Suppression rate by year/industry:")
    print(supp_rate)

    fact_qcew.to_csv(
        os.path.join(
            OUT_DIR,
            "fact_qcew_2018_2023.csv"),
        index=False)
    print(f"  Wrote fact_qcew_2018_2023.csv ({len(fact_qcew)} rows)")

    print("\nStep 5: building dim_county and dim_naics...")
    area_titles = download_title_table(
        "area").drop_duplicates(subset="area_fips")
    county_fips = sorted(fact_qcew["area_fips"].unique())
    dim_county = area_titles[area_titles["area_fips"].isin(county_fips)].copy()
    dim_county["state_name"] = dim_county["area_title"].str.split(", ").str[-1]
    dim_county.to_csv(os.path.join(OUT_DIR, "dim_county.csv"), index=False)
    print(f"  Wrote dim_county.csv ({len(dim_county)} rows)")

    industry_titles = download_title_table("industry")
    dim_naics = industry_titles[
        industry_titles["industry_code"].isin(["484", "493"])
    ]
    dim_naics.to_csv(os.path.join(OUT_DIR, "dim_naics.csv"), index=False)
    print(f"  Wrote dim_naics.csv ({len(dim_naics)} rows)")

    print(
        "\nDone. All three files are ready to import into cloud MySQL via "
        "Workbench's Table Data Import Wizard, in this order: "
        "dim_naics -> dim_county -> fact_qcew."
    )


if __name__ == "__main__":
    main()
