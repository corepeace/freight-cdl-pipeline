"""
load_faf_normalized.py
Loads the cleaned FAF extract (2018-2023, Truck mode, Domestic+Import,
destination x commodity grain) into Aiven MySQL.

BEFORE running this: run fix_faf_schema.sql in Workbench first --
it rebuilds fact_faf to match this data's actual columns and adds the
short-name column to dim_faf_region.

Reads credentials from aiven_config.env, sitting in the SAME folder
as this script (same pattern as load_qcew_normalized.py):
    DB_HOST=...
    DB_USER=...
    DB_PASSWORD=...
    DB_PORT=...
    DB_NAME=defaultdb
"""

import os
import ssl
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

CONFIG_FILE = os.path.join(
    os.path.dirname(
        os.path.abspath(__file__)),
    "aiven_config.env")
if not os.path.exists(CONFIG_FILE):
    raise FileNotFoundError(
        f"Could not find {CONFIG_FILE}\n"
        f"Create a file named 'aiven_config.env' in the same folder as this "
        f"script, with DB_HOST, DB_USER, DB_PASSWORD, DB_PORT, DB_NAME on "
        f"separate lines."
    )
load_dotenv(CONFIG_FILE)

DB_HOST = os.environ["DB_HOST"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]
DB_PORT = os.environ.get("DB_PORT", "3306")
DB_NAME = os.environ.get("DB_NAME", "defaultdb")

# Same SSL fix as load_qcew_normalized.py -- Aiven requires encryption
# but its CA chain isn't in Python's default trust store.
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

engine = create_engine(
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}",
    connect_args={"ssl": ssl_context},
    pool_pre_ping=True,
)

HERE = os.path.dirname(os.path.abspath(__file__))


def load_table(csv_name, table_name, dtype_overrides=None):
    path = os.path.join(HERE, csv_name)
    df = pd.read_csv(path, dtype=dtype_overrides or {})
    df.to_sql(
        table_name,
        engine,
        if_exists="append",
        index=False,
        chunksize=5000)
    print(f"Loaded {len(df):>6} rows -> {table_name}")


if __name__ == "__main__":
    # Dimensions before the fact table (FK constraints).
    load_table("dim_sctg.csv", "dim_sctg", {"sctg2": str})
    load_table("dim_faf_region.csv", "dim_faf_region", {"faf_region_id": str})
    load_table(
        "fact_faf_truck_2018_2023.csv",
        "fact_faf",
        {"dms_dest": str, "sctg2": str},
    )

    with engine.connect() as conn:
        row_count = conn.execute(
            text("SELECT COUNT(*) FROM fact_faf")).scalar()
        dup_count = conn.execute(text("""
            SELECT COUNT(*) FROM (
                SELECT dms_dest, sctg2, year
                FROM fact_faf
                GROUP BY dms_dest, sctg2, year
                HAVING COUNT(*) > 1
            ) dupes
        """)).scalar()
        region_count = conn.execute(
            text("SELECT COUNT(*) FROM dim_faf_region")).scalar()
        sctg_count = conn.execute(
            text("SELECT COUNT(*) FROM dim_sctg")).scalar()

    print(f"\nfact_faf total rows: {row_count}")
    print(f"dim_faf_region rows: {region_count}")
    print(f"dim_sctg rows: {sctg_count}")
    print(f"Duplicate primary keys: {dup_count} (should be 0)")
