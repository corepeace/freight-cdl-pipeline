"""
load_qcew_normalized.py
Loads the corrected, normalized QCEW extract (2018-2023, NAICS 484 & 493,
county-level, private sector) into Aiven MySQL, replacing the old flat
`qcew_freight_labor` table.

Run schema_mysql.sql against your Aiven `defaultdb` first (via phpMyAdmin's
SQL tab, or `mysql` CLI) to create the 8 tables, then run this script.

Reads credentials from a plain-named config file (not .env, to avoid
Windows hidden-file confusion): aiven_config.env, sitting in the SAME
folder as this script. That file should contain:
    DB_HOST=...
    DB_USER=...
    DB_PASSWORD=...
    DB_PORT=...
    DB_NAME=defaultdb
"""

import ssl
import os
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

# Cloud MySQL requires an encrypted connection, but its certificate chain
# isn't in Python's default trust store. This connects encrypted without
# strictly validating the CA chain -- the same effective behavior as
# Workbench's SSL "Require" mode (not "Verify CA").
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
    # Order matters: dimensions before the fact table (FK constraints).
    load_table("dim_naics.csv", "dim_naics", {"industry_code": str})
    load_table("dim_county.csv", "dim_county", {"area_fips": str})
    load_table(
        "fact_qcew_2018_2023.csv",
        "fact_qcew",
        {"area_fips": str, "own_code": str, "industry_code": str},
    )

    # Verification, mirroring the old dashboard checks (row counts +
    # suppression flag), updated for the normalized schema:
    with engine.connect() as conn:
        row_count = conn.execute(
            text("SELECT COUNT(*) FROM fact_qcew")).scalar()
        supp_count = conn.execute(
            text("SELECT COUNT(*) FROM fact_qcew WHERE is_suppressed = TRUE")
        ).scalar()
        dup_count = conn.execute(text("""
            SELECT COUNT(*) FROM (
                SELECT area_fips, own_code, industry_code, year
                FROM fact_qcew
                GROUP BY area_fips, own_code, industry_code, year
                HAVING COUNT(*) > 1
            ) dupes
        """)).scalar()

    print(f"\nfact_qcew total rows: {row_count}")
    print(f"Suppressed rows (is_suppressed = TRUE): {supp_count} "
          f"({supp_count / row_count:.1%})")
    print(f"Duplicate primary keys: {dup_count} (should be 0)")
