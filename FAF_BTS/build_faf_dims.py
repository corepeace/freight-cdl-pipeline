"""
build_faf_dims.py
------------------------------------------------------------
Builds dim_faf_region.csv and dim_sctg.csv directly from BTS's
FAF5_metadata.xlsx workbook -- no DTT export file needed. Run this
once before clean_faf_full.py, which validates against these two
files.

Inputs (same folder as this script):
    FAF5_metadata.xlsx

Outputs (written next to this script):
    dim_faf_region.csv
    dim_sctg.csv

Run:
    python build_faf_dims.py
------------------------------------------------------------
"""

import os
import sys
import pandas as pd
import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
INPUT_XLSX = os.path.join(HERE, "FAF5_metadata.xlsx")
REQUIRED_SHEETS = ["FAF Zone (Domestic)", "Commodity (SCTG2)"]


def fail(message):
    print(f"\nERROR: {message}")
    sys.exit(1)


def main():
    if not os.path.exists(INPUT_XLSX):
        fail(
            f"Could not find {INPUT_XLSX}. "
            "Make sure FAF5_metadata.xlsx is in this folder."
        )

    wb = openpyxl.load_workbook(INPUT_XLSX, read_only=True)
    missing = [s for s in REQUIRED_SHEETS if s not in wb.sheetnames]
    if missing:
        fail(
            f"Missing expected sheet(s): {missing}. "
            f"Sheets found: {wb.sheetnames}"
        )

    ws = wb["FAF Zone (Domestic)"]
    rows = list(ws.iter_rows(values_only=True))
    dim_region = pd.DataFrame(rows[1:],
                              columns=["faf_region_id",
                                       "faf_region_name_short",
                                       "faf_region_name"])
    dim_region["faf_region_id"] = dim_region["faf_region_id"].astype(
        str).str.zfill(3)
    dim_region.to_csv(os.path.join(HERE, "dim_faf_region.csv"), index=False)
    print(f"Wrote dim_faf_region.csv ({len(dim_region)} rows)")

    ws2 = wb["Commodity (SCTG2)"]
    rows2 = list(ws2.iter_rows(values_only=True))
    dim_sctg = pd.DataFrame(rows2[1:], columns=["sctg2", "commodity_title"])
    dim_sctg["sctg2"] = dim_sctg["sctg2"].astype(str).str.zfill(2)
    dim_sctg.to_csv(os.path.join(HERE, "dim_sctg.csv"), index=False)
    print(f"Wrote dim_sctg.csv ({len(dim_sctg)} rows)")


if __name__ == "__main__":
    main()
