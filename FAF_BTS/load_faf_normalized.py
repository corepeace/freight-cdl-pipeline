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
from sqlalchemy import URL, create_engine, text
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(HERE)
CONFIG_CANDIDATES = (
    os.path.join(HERE, "db_config.env"),
    os.path.join(HERE, "aiven_config.env"),
    os.path.join(PROJECT_ROOT, "CrossWalk", "db_config.env"),
    os.path.join(PROJECT_ROOT, "CrossWalk", "aiven_config.env"),
)
CONFIG_FILE = next((p for p in CONFIG_CANDIDATES if os.path.exists(p)), None)
if CONFIG_FILE is None:
    raise FileNotFoundError(
        f"Could not find db_config.env in {HERE} or CrossWalk/\n"
        f"Create a file named 'db_config.env' with DB_HOST, DB_USER, "
        f"DB_PASSWORD, DB_PORT, DB_NAME on separate lines."
    )
load_dotenv(CONFIG_FILE)

DB_HOST = os.environ["DB_HOST"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_NAME = os.environ.get("DB_NAME", "defaultdb")

# Same SSL fix as load_qcew_normalized.py -- cloud MySQL requires encryption
# but its CA chain isn't in Python's default trust store.
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

url = URL.create(
    drivername="mysql+pymysql",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME,
)
engine = create_engine(
    url,
    connect_args={"ssl": ssl_context},
    pool_pre_ping=True,
)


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
