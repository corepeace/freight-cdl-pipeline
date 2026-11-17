"""
clean_faf_full.py
------------------------------------------------------------
Cleans the FULL FAF5.7.1 regional CSV (the direct BTS/ORNL download,
~663MB, origin x destination x mode x commodity x trade_type x
distance_band grain) down to what the project's Gap Index needs:
inbound truck tonnage and value, by destination region, by
commodity, by year -- summed across all origins.

Filters applied:
    dms_mode == 1        (Truck only -- matches the business question's
                           "inbound truck tonnage" wording)
    trade_type in (1, 2) (Domestic + Import flows -- freight actually
                           arriving in the region; Export (3) is
                           freight just leaving the country and is
                           excluded)
    years 2018-2023       (2024 is preliminary per the project scope
                           and is dropped entirely, not just flagged)

Known data quirk this script handles: in the raw file, region and
commodity codes (dms_orig, dms_dest, sctg2, dms_mode, trade_type) are
stored as bare integers, NOT zero-padded strings -- e.g. sctg2 shows
up as 1, not "01". Read with dtype=str and re-pad explicitly, or joins
against dim_faf_region/dim_sctg (which use zero-padded codes from
BTS's metadata workbook) will silently fail to match.

Inputs (place in the same folder as this script):
    FAF5.7.1_2018-2024.csv   -- the extracted full regional file
                                 (edit RAW_FILENAME below if yours is
                                 named differently)
    dim_faf_region.csv       -- from build_faf_dims.py,
                                 used here only to validate destination
                                 codes, not rebuilt
    dim_sctg.csv              -- from build_faf_dims.py, for commodity codes

Output:
    fact_faf_truck_2018_2023.csv -- long format: one row per
                                     (dms_dest, sctg2, year)

Requirements:
    pip install pandas

Run:
    python clean_faf_full.py
------------------------------------------------------------
"""

import os
import sys
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
# <-- edit if your extracted file is named differently
RAW_FILENAME = "FAF5.7.1_2018-2024.csv"
RAW_PATH = os.path.join(HERE, RAW_FILENAME)
DIM_REGION_PATH = os.path.join(HERE, "dim_faf_region.csv")
DIM_SCTG_PATH = os.path.join(HERE, "dim_sctg.csv")

# 2024 intentionally excluded -- preliminary
YEARS = [2018, 2019, 2020, 2021, 2022, 2023]
TRUCK_MODE = "1"
# excludes trade_type 3 (Export)
DOMESTIC_AND_IMPORT = {"1", "2"}
CHUNK_SIZE = 500_000


def fail(message):
    print(f"\nERROR: {message}")
    sys.exit(1)


def validate_inputs_exist():
    missing = [
        p for p in (
            RAW_PATH,
            DIM_REGION_PATH,
            DIM_SCTG_PATH) if not os.path.exists(p)]
    if missing:
        fail(
            "Could not find the following input file(s):\n  "
            + "\n  ".join(missing)
            + "\nMake sure the extracted FAF5.7.1 CSV "
            "(check RAW_FILENAME matches its real name), "
            "and dim_faf_region.csv / dim_sctg.csv from build_faf_dims.py, "
            "all sit in this same folder."
        )


def process():
    keep_cols = ["dms_dest", "sctg2", "dms_mode", "trade_type"]
    for y in YEARS:
        keep_cols += [f"tons_{y}", f"value_{y}"]

    # dtype=str on every code column -- this is the leading-zero fix.
    dtype_map = {
        "dms_dest": str,
        "sctg2": str,
        "dms_mode": str,
        "trade_type": str}

    print(f"Reading {RAW_FILENAME} in chunks of {CHUNK_SIZE:,} rows "
          f"(this file is large; this may take a few minutes)...")

    totals = {}   # (dms_dest, sctg2, year) -> [tons_sum, value_sum]
    rows_seen = 0
    rows_kept = 0

    for chunk in pd.read_csv(RAW_PATH, usecols=keep_cols,
                             dtype=dtype_map, chunksize=CHUNK_SIZE):
        rows_seen += len(chunk)
        filtered = chunk[
            (chunk["dms_mode"] == TRUCK_MODE) &
            (chunk["trade_type"].isin(DOMESTIC_AND_IMPORT))
        ]
        rows_kept += len(filtered)
        if filtered.empty:
            continue

        filtered = filtered.copy()
        filtered["dms_dest"] = filtered["dms_dest"].str.zfill(3)
        filtered["sctg2"] = filtered["sctg2"].str.zfill(2)

        for y in YEARS:
            tons_col, val_col = f"tons_{y}", f"value_{y}"
            grouped = filtered.groupby(["dms_dest", "sctg2"])[
                [tons_col, val_col]].sum()
            for (dest, sctg), (tons, val) in grouped.iterrows():
                key = (dest, sctg, y)
                if key not in totals:
                    totals[key] = [0.0, 0.0]
                totals[key][0] += tons
                totals[key][1] += val

    print(
        f"  Rows read: {rows_seen:,} | "
        f"rows matching Truck+Domestic/Import filter: {rows_kept:,}"
    )

    records = [
        {"dms_dest": d, "sctg2": s, "year": y, "tons_thousand": vals[0],
         "value_million": vals[1], "is_preliminary": False}
        for (d, s, y), vals in totals.items()
    ]
    fact_faf = pd.DataFrame.from_records(records)
    fact_faf = fact_faf.sort_values(
        ["dms_dest", "sctg2", "year"]).reset_index(drop=True)
    print(
        f"  Aggregated to {len(fact_faf)} "
        "(destination, commodity, year) rows"
    )
    return fact_faf


def validate_against_dims(fact_faf):
    dim_region = pd.read_csv(DIM_REGION_PATH, dtype={"faf_region_id": str})
    dim_sctg = pd.read_csv(DIM_SCTG_PATH, dtype={"sctg2": str})

    missing_dest = set(fact_faf["dms_dest"]) - set(dim_region["faf_region_id"])
    missing_sctg = set(fact_faf["sctg2"]) - set(dim_sctg["sctg2"])
    dupes = fact_faf.duplicated(subset=["dms_dest", "sctg2", "year"]).sum()

    print(f"\nValidation:")
    print(
        f"  dms_dest values missing from dim_faf_region: {len(missing_dest)}"
    )
    print(f"  sctg2 values missing from dim_sctg: {len(missing_sctg)}")
    print(f"  duplicate (dms_dest, sctg2, year) rows: {dupes}")

    if missing_dest or missing_sctg or dupes:
        fail("Referential integrity problems found -- no output file written. "
             "Check for a dtype/zero-padding mismatch between this script and "
             "dim_faf_region.csv / dim_sctg.csv.")
    print("  OK: every reference resolves, no duplicates.")


def main():
    print("Step 0: validating inputs exist...")
    validate_inputs_exist()

    print(
        "\nStep 1: filtering to Truck mode + Domestic/Import, "
        "summing across origins..."
    )
    fact_faf = process()

    print("\nStep 2: validating against dim_faf_region / dim_sctg...")
    validate_against_dims(fact_faf)

    out_path = os.path.join(HERE, "fact_faf_truck_2018_2023.csv")
    fact_faf.to_csv(out_path, index=False)
    print(f"\nWrote {out_path}")


if __name__ == "__main__":
    main()
