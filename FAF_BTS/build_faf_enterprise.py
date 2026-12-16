"""
build_faf_enterprise.py
--------------------------------------------------------------------
Streams the full FAF5.7.1 regional dataset (2018-2024) in Pandas chunks
directly from the downloaded ZIP (or local CSV) and aggregates it into
a lean, warehouse-ready table before loading to Azure MySQL.

Fixes from commercial teardown:
  - Restores modes 1 (Truck), 2 (Rail), and 5 (Multiple Modes / Intermodal)
    instead of throwing away rail and intermodal gateways.
  - Preserves export staging (trade_type = 3) separately from Domestic +
    Import flows (trade_type in {1, 2}).
  - Distinguishes true inter-zone inbound/outbound freight (is_interzone = 1,
    dms_orig != dms_dest) from intra-zone local deliveries (is_interzone = 0).
  - Includes 2024 estimates alongside 2018-2023 and carries constant-dollar
    value_million for value-based Gap validation.
  - Updates dim_sctg.csv with corrected warehouse storage classes
    (moving SCTG 01 Live Animals out of Cold-chain and separating SCTG 07
    Mixed/Shelf-Stable Foodstuffs from Meat/Seafood & Ag Perishables).
"""

import os
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SCRATCH_ZIP = Path(os.environ.get("FAF_ZIP_PATH", HERE / "FAF5.7.1_2018-2024.zip"))
LOCAL_CSV = HERE / "FAF5.7.1_2018-2024.csv"

YEARS = [2018, 2019, 2020, 2021, 2022, 2023, 2024]
KEEP_MODES = {"1", "2", "5"}
KEEP_TRADES = {"1", "2", "3"}
CHUNK_SIZE = 500_000

COLD_CHAIN = {"03", "05"}             # Fresh ag / produce & meat/seafood
SHELF_STABLE_FOOD = {"07"}            # Mixed/mostly shelf-stable foodstuffs
SECURE_HIGH_VALUE = {"08", "09", "21", "35", "38"}
BULK_NON_WAREHOUSE = {
    "01", "02", "04", "10", "11", "12", "13", "14", "15", "16", "17",
    "18", "19", "22", "25", "31", "41",
}


def open_faf_stream():
    if LOCAL_CSV.exists():
        return open(LOCAL_CSV, "rb"), None
    if SCRATCH_ZIP.exists():
        zf = zipfile.ZipFile(SCRATCH_ZIP)
        csv_name = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
        return zf.open(csv_name), zf
    raise FileNotFoundError(f"Neither {LOCAL_CSV} nor {SCRATCH_ZIP} found.")


def main():
    keep_cols = ["dms_orig", "dms_dest", "dms_mode", "sctg2", "trade_type"]
    for y in YEARS:
        keep_cols += [f"tons_{y}", f"value_{y}"]
    dtypes = {c: str for c in ["dms_orig", "dms_dest", "dms_mode", "sctg2", "trade_type"]}

    print("1. Streaming FAF5.7.1 (2018-2024) in 500k-row Pandas chunks...")
    fh, zf = open_faf_stream()
    aggs = []
    rows_read = 0
    rows_kept = 0
    try:
        for chunk in pd.read_csv(fh, usecols=keep_cols, dtype=dtypes, chunksize=CHUNK_SIZE):
            rows_read += len(chunk)
            sub = chunk[
                chunk["dms_mode"].isin(KEEP_MODES)
                & chunk["trade_type"].isin(KEEP_TRADES)
            ].copy()
            if sub.empty:
                continue
            rows_kept += len(sub)

            sub["dms_orig"] = sub["dms_orig"].str.zfill(3)
            sub["dms_dest"] = sub["dms_dest"].str.zfill(3)
            sub["sctg2"] = sub["sctg2"].str.zfill(2)
            sub["dms_mode"] = sub["dms_mode"].str.strip()
            sub["flow_type"] = np.select(
                [sub["trade_type"] == "1", sub["trade_type"] == "2"],
                ["domestic", "import"],
                default="export_staging",
            )
            sub["is_interzone"] = (sub["dms_orig"] != sub["dms_dest"]).astype(int)

            grp_cols = ["dms_dest", "sctg2", "dms_mode", "flow_type", "is_interzone"]
            val_cols = [f"tons_{y}" for y in YEARS] + [f"value_{y}" for y in YEARS]
            for vc in val_cols:
                sub[vc] = pd.to_numeric(sub[vc], errors="coerce").fillna(0.0)
            aggs.append(sub.groupby(grp_cols, as_index=False)[val_cols].sum())
    finally:
        fh.close()
        if zf is not None:
            zf.close()

    print(f"   Read {rows_read:,} raw rows | kept {rows_kept:,} rows (modes 1,2,5; trades 1,2,3)")

    grp_cols = ["dms_dest", "sctg2", "dms_mode", "flow_type", "is_interzone"]
    wide = pd.concat(aggs, ignore_index=True).groupby(grp_cols, as_index=False).sum()

    # Melt wide years into compact long format and drop zero-activity rows to save Azure space
    long_frames = []
    for y in YEARS:
        frame = wide[grp_cols].copy()
        frame["year"] = y
        frame["tons_thousand"] = wide[f"tons_{y}"].round(4)
        frame["value_million"] = wide[f"value_{y}"].round(4)
        frame["is_preliminary"] = int(y == 2024)
        frame = frame[(frame["tons_thousand"] > 0) | (frame["value_million"] > 0)]
        long_frames.append(frame)

    fact_faf = (
        pd.concat(long_frames, ignore_index=True)
        .sort_values(["dms_dest", "sctg2", "dms_mode", "flow_type", "is_interzone", "year"])
        .reset_index(drop=True)
    )

    # Validate dimensions & enrich dim_sctg.csv + dim_mode.csv
    dim_reg = pd.read_csv(HERE / "dim_faf_region.csv", dtype={"faf_region_id": str})
    dim_reg["faf_region_id"] = dim_reg["faf_region_id"].str.zfill(3)
    for col in ("faf_region_name_short", "faf_region_name"):
        dim_reg[col] = dim_reg[col].astype(str).str.replace("_x000D_", "", regex=False).str.strip()
    dim_reg.to_csv(HERE / "dim_faf_region.csv", index=False)

    dim_sctg = pd.read_csv(HERE / "dim_sctg.csv", dtype={"sctg2": str})
    dim_sctg["sctg2"] = dim_sctg["sctg2"].str.zfill(2)
    dim_sctg["storage_class"] = np.select(
        [
            dim_sctg["sctg2"].isin(COLD_CHAIN),
            dim_sctg["sctg2"].isin(SHELF_STABLE_FOOD),
            dim_sctg["sctg2"].isin(SECURE_HIGH_VALUE),
            dim_sctg["sctg2"].isin(BULK_NON_WAREHOUSE),
        ],
        [
            "Cold-chain (perishable)",
            "Food & beverage (mixed/dry)",
            "Secure / high-value",
            "Bulk (non-warehouse)",
        ],
        default="General dry",
    )
    dim_sctg.to_csv(HERE / "dim_sctg.csv", index=False)

    dim_mode = pd.DataFrame(
        [
            {"dms_mode": "1", "mode_title": "Truck"},
            {"dms_mode": "2", "mode_title": "Rail"},
            {"dms_mode": "5", "mode_title": "Multiple modes & mail (Intermodal)"},
        ]
    )
    dim_mode.to_csv(HERE / "dim_mode.csv", index=False)

    missing_dest = set(fact_faf["dms_dest"]) - set(dim_reg["faf_region_id"])
    missing_sctg = set(fact_faf["sctg2"]) - set(dim_sctg["sctg2"])
    if missing_dest or missing_sctg:
        raise ValueError(f"Unmatched FK values: dest={missing_dest}, sctg={missing_sctg}")

    out_path = HERE / "fact_faf_2018_2024.csv"
    fact_faf.to_csv(out_path, index=False)
    print(
        f"2. Wrote {out_path.name}: {len(fact_faf):,} rows "
        f"({out_path.stat().st_size / 1024 / 1024:.2f} MB)"
    )


if __name__ == "__main__":
    main()
