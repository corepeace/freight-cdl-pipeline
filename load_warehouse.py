"""
load_warehouse.py
--------------------------------------------------------------------
Applies the canonical MySQL 8.0 schema and loads all pre-cleaned,
Pandas-compressed datasets into Azure / Aiven MySQL in strict
foreign-key order using batched multi-row inserts.
"""

import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Question"))
from db_conn import get_engine  # noqa: E402

SCHEMA_FILE = (
    ROOT / "FINAL_SUBMISSION" / "Relational Database Schema & Data Staging" / "schema_mysql.sql"
)


def execute_ddl(conn, sql_path: Path):
    lines = [
        ln for ln in sql_path.read_text(encoding="utf-8").splitlines()
        if not ln.strip().startswith("--")
    ]
    for stmt in "\n".join(lines).split(";"):
        stmt = stmt.strip()
        if stmt:
            conn.execute(text(stmt))


def load_csv(engine, path: Path, table: str, dtypes: dict, cols=None, chunksize=2000):
    df = pd.read_csv(path, dtype=dtypes)
    if cols:
        df = df[cols]
    df.to_sql(table, engine, if_exists="append", index=False, method="multi", chunksize=chunksize)
    print(f"  Loaded {len(df):>7,} rows -> {table}")


def main():
    engine = get_engine()
    print("1. Initializing canonical 10-table MySQL schema...")
    with engine.begin() as conn:
        execute_ddl(conn, SCHEMA_FILE)

    print("2. Loading dimensions & spatial bridge...")
    load_csv(engine, ROOT / "QCEW" / "dim_county.csv", "dim_county", {"area_fips": str})
    load_csv(engine, ROOT / "QCEW" / "dim_naics.csv", "dim_naics", {"industry_code": str})
    load_csv(engine, ROOT / "QCEW" / "dim_cpi.csv", "dim_cpi", {"year": int})
    load_csv(engine, ROOT / "FAF_BTS" / "dim_faf_region.csv", "dim_faf_region", {"faf_region_id": str})
    load_csv(engine, ROOT / "FAF_BTS" / "dim_sctg.csv", "dim_sctg", {"sctg2": str})
    load_csv(engine, ROOT / "FAF_BTS" / "dim_mode.csv", "dim_mode", {"dms_mode": str})
    load_csv(
        engine,
        ROOT / "CrossWalk" / "xwalk_region_county.csv",
        "xwalk_region_county",
        {"area_fips": str, "faf_region_id": str},
        cols=["area_fips", "faf_region_id"],
    )

    print("3. Loading compact fact tables (2018-2025 QCEW, 2018-2024 FAF5, FMCSA county summary)...")
    load_csv(
        engine,
        ROOT / "QCEW" / "fact_qcew_2018_2025.csv",
        "fact_qcew",
        {"area_fips": str, "industry_code": str},
        chunksize=1500,
    )
    load_csv(
        engine,
        ROOT / "FAF_BTS" / "fact_faf_2018_2024.csv",
        "fact_faf",
        {"dms_dest": str, "sctg2": str, "dms_mode": str},
        chunksize=2000,
    )
    load_csv(
        engine,
        ROOT / "QCEW" / "fact_fmcsa_county.csv",
        "fact_fmcsa_county",
        {"area_fips": str},
    )

    print("\n4. Verifying Azure MySQL table footprint:")
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT TABLE_NAME, TABLE_ROWS, ROUND((DATA_LENGTH+INDEX_LENGTH)/1024/1024, 2) AS mb "
                "FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = DATABASE() ORDER BY 3 DESC"
            )
        ).fetchall()
        total_mb = sum(float(r[2] or 0) for r in rows)
        for name, cnt, mb in rows:
            print(f"  {name:22s} rows~{cnt:>7,}  size={mb} MB")
        print(f"  TOTAL DATABASE FOOTPRINT: {total_mb:.2f} MB")
    engine.dispose()


if __name__ == "__main__":
    main()
