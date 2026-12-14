"""
Load xwalk_region_county.csv into the existing xwalk_region_county table
in Aiven.

The live table (confirmed via SHOW CREATE TABLE in Workbench) is a lean
bridge table, not a wide descriptive table:

    CREATE TABLE xwalk_region_county (
        area_fips      CHAR(5)      NOT NULL,
        faf_region_id  VARCHAR(10)  NOT NULL,
        PRIMARY KEY (area_fips, faf_region_id),
        FOREIGN KEY (area_fips)     REFERENCES dim_county(area_fips),
        FOREIGN KEY (faf_region_id) REFERENCES dim_faf_region(faf_region_id)
    )

So only area_fips and faf_region_id are loaded here. county_name,
state_name, cfs_area_name, and match_type stay in the CSV as a documented
audit trail of *how* each county was matched (cbsa / csa / remainder /
manual_override), but are not written to the database -- county_name and
state_name are already in dim_county, and cfs_area_name's information is
already in dim_faf_region.

This script does NOT create the table (it already exists). It verifies the
live column set matches what's expected, then does a full refresh inside a
single real transaction: DELETE existing rows, INSERT the new ones, commit
once. Unlike TRUNCATE (which is DDL and auto-commits in MySQL, breaking
rollback), DELETE is transactional -- if the insert fails partway, the
whole transaction rolls back and the table is left exactly as it was
before the script ran. At ~3,100 rows this is fast; there's no need for a
staging-table swap at this size.

Before touching the database, it also checks every area_fips and
faf_region_id in the CSV against what's already in dim_county and
dim_faf_region, so a foreign-key violation shows up as a clear Python
error listing the offending values, not a buried MySQL error mid-insert.

Expects aiven_config.env in the same folder, with the same variable names
used by the team's other loaders (e.g. load_faf_normalized.py):
    DB_HOST
    DB_PORT
    DB_USER
    DB_PASSWORD
    DB_NAME

TLS: matches load_faf_normalized.py's SSL setup exactly (an unconditional
SSL context with certificate verification disabled, since Aiven requires
encryption but its CA chain isn't in Python's default trust store) rather
than making it optional -- so this loader connects the same way every
other loader in the project does, not differently depending on whether a
cert path happens to be set.
"""

import os
import ssl
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, inspect, text

SCRIPT_DIR = Path(__file__).resolve().parent
CSV_INPUT = SCRIPT_DIR / "xwalk_region_county.csv"
TABLE_NAME = "xwalk_region_county"
EXPECTED_COLUMNS = {"area_fips", "faf_region_id"}
DB_VAR_NAMES = ["DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"]


def build_engine():
    config_file = next(
        (
            p
            for p in (
                SCRIPT_DIR / "db_config.env",
                SCRIPT_DIR / "aiven_config.env",
            )
            if p.exists()
        ),
        None,
    )
    if config_file is None:
        # load_dotenv() silently does nothing if the file is missing --
        # without this check, the script would fall through to whatever
        # DB_* values happen to already be sitting in the shell environment
        # (stale exports, another project's config) instead of failing
        # clearly. Matches the explicit check load_faf_normalized.py does
        # before calling load_dotenv().
        raise FileNotFoundError(
            f"Could not find {SCRIPT_DIR / 'db_config.env'} (or aiven_config.env)\n"
            "Create a file named 'db_config.env' in the same folder as "
            "this script, with DB_HOST, DB_USER, DB_PASSWORD, DB_PORT, "
            "DB_NAME on separate lines."
        )
    # load_dotenv() defaults to override=False (left as-is, deliberately --
    # it's the safer default: it means a properly-managed environment
    # variable, e.g. from a CI/CD secret store, can't be silently clobbered
    # by a stray or stale config file). The tradeoff is that it fails
    # silently in the other direction: if a DB_* variable already happens
    # to be set in the shell, aiven_config.env is quietly ignored for that
    # variable. This check only adds visibility into that, it doesn't
    # change the (correct) precedence behavior.
    already_set = [name for name in DB_VAR_NAMES if os.getenv(name)]
    if already_set:
        print(
            f"Note: {already_set} already set in the environment -- these "
            "will take precedence over aiven_config.env (load_dotenv runs "
            "with override=False). If that's not intended, unset them "
            "before running, or check where they're coming from."
        )

    load_dotenv(config_file)

    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT")
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    database = os.getenv("DB_NAME")

    missing = [
        name
        for name, val in [
            ("DB_HOST", host),
            ("DB_PORT", port),
            ("DB_USER", user),
            ("DB_PASSWORD", password),
            ("DB_NAME", database),
        ]
        if not val
    ]
    if missing:
        raise RuntimeError(
            f"Missing variables in aiven_config.env: {missing}. "
            "Check aiven_config.env is in the same folder as this script."
        )

    try:
        port_int = int(port)
    except ValueError:
        raise RuntimeError(f"DB_PORT must be a number, got: {port!r}")

    # Same SSL fix as load_faf_normalized.py / load_qcew_normalized.py --
    # Aiven requires encryption but its CA chain isn't in Python's default
    # trust store. Applied unconditionally, matching those scripts exactly,
    # rather than only when a cert path happens to be configured.
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    # URL.create() percent-encodes the username/password for us. Building
    # this as an f-string instead would silently break (or misparse into
    # the wrong field) if the password contains any URL-reserved character
    # such as @ : / # % -- which a generated or rotated password easily
    # could.
    url = URL.create(
        drivername="mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port_int,
        database=database,
    )
    return create_engine(
        url,
        connect_args={"ssl": ssl_context},
        pool_pre_ping=True,
    )


def main():
    if not CSV_INPUT.exists():
        raise FileNotFoundError(
            f"{CSV_INPUT} not found -- run build_region_crosswalk.py first."
        )

    df_full = pd.read_csv(
        CSV_INPUT,
        dtype={
            "area_fips": str,
            "faf_region_id": str})
    print(f"Loaded {len(df_full)} rows from {CSV_INPUT.name}")

    required_columns = {
        "area_fips", "county_name", "state_name",
        "faf_region_id", "cfs_area_name", "match_type",
    }
    missing_columns = required_columns.difference(df_full.columns)
    if missing_columns:
        raise ValueError(
            f"CSV is missing expected columns: {sorted(missing_columns)}"
        )

    if df_full["area_fips"].duplicated().any():
        raise ValueError(
            "Duplicate area_fips values in CSV -- refusing to load.")
    if df_full[["area_fips", "faf_region_id"]].isna().any().any():
        raise ValueError(
            "Null area_fips/faf_region_id in CSV -- refusing to load.")

    # Only area_fips + faf_region_id go into the database -- see module
    # docstring for why the other columns stay CSV-only.
    df = df_full[["area_fips", "faf_region_id"]].copy()

    engine = build_engine()
    inspector = inspect(engine)

    if TABLE_NAME not in inspector.get_table_names():
        raise RuntimeError(
            f"{TABLE_NAME} does not exist in the database. This script "
            "expects the table to already exist (confirmed via Workbench) "
            "and only refreshes its data -- it does not create tables."
        )

    live_columns = {col["name"] for col in inspector.get_columns(TABLE_NAME)}
    if live_columns != EXPECTED_COLUMNS:
        raise RuntimeError(
            f"{TABLE_NAME}'s live columns {sorted(live_columns)} don't match "
            f"what this script expects {sorted(EXPECTED_COLUMNS)}. The table "
            "was likely changed since this script was last reviewed -- stop "
            "and check SHOW CREATE TABLE xwalk_region_county again before "
            "re-running."
        )

    # The DELETE + INSERT rollback guarantee below only holds on a
    # transactional engine. On MyISAM (no transaction support), a failed
    # insert after the DELETE would leave the table empty with no way back
    # -- silently defeating the whole point of avoiding TRUNCATE. The
    # project schema specifies InnoDB, but that's a stated intent, not a
    # guarantee about what's actually live, so it's verified here rather
    # than assumed.
    with engine.connect() as conn:
        engine_name = conn.execute(
            text(
                "SELECT ENGINE FROM INFORMATION_SCHEMA.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :table"
            ),
            {"table": TABLE_NAME},
        ).scalar()
    if engine_name != "InnoDB":
        raise RuntimeError(
            f"{TABLE_NAME} is using the {engine_name} storage engine, not "
            "InnoDB. This script's DELETE+INSERT rollback safety depends on "
            "a transactional engine -- refusing to run until the table is "
            "confirmed or converted to InnoDB "
            "(ALTER TABLE xwalk_region_county ENGINE=InnoDB)."
        )
    print(
        f"Storage engine confirmed: {engine_name} "
        "(transactional rollback is safe)."
    )

    # Pre-flight FK check: catch bad references in Python with a clear
    # message, rather than letting MySQL reject the whole insert mid-load.
    with engine.connect() as conn:
        dim_county_df = pd.read_sql(
            text(
                "SELECT area_fips, area_title, state_name "
                "FROM dim_county"
            ),
            conn,
        )
        known_regions = set(
            pd.read_sql(
                text("SELECT faf_region_id FROM dim_faf_region"),
                conn)["faf_region_id"]
        )
    # Every dim_county row is a valid FK target, regardless of scope --
    # territories and synthetic rows are still real rows in dim_county.
    known_counties = set(dim_county_df["area_fips"])

    # In-scope set mirrors build_region_crosswalk.py's own exclusion logic
    # exactly (Puerto Rico, U.S. Virgin Islands, and synthetic "Unknown Or
    # Undefined" rows are not part of the crosswalk by design), so the two
    # scripts' definitions of "in scope" can't silently drift apart.
    territory_mask = dim_county_df["state_name"].isin(
        ["Puerto Rico", "Virgin Islands"])
    unknown_mask = dim_county_df["area_title"].str.match(
        r"(?i)^unknown or undefined(?:,|$)", na=False
    ) & ~territory_mask
    in_scope_counties = set(
        dim_county_df.loc[~(territory_mask | unknown_mask), "area_fips"])

    # Coverage check -- performed BEFORE the destructive DELETE below, not
    # after, and as an exact set comparison rather than a row count. A count
    # check alone (even a correct one) would still pass a CSV that swapped
    # an in-scope county out for an out-of-scope one, since the totals would
    # match while the actual coverage was wrong.
    if len(df) == 0:
        raise ValueError(
            "xwalk_region_county.csv has zero rows -- refusing to refresh "
            f"{TABLE_NAME} with an empty file."
        )
    csv_counties = set(df["area_fips"])
    missing_from_csv = in_scope_counties - csv_counties
    unexpected_in_csv = csv_counties - in_scope_counties
    if missing_from_csv or unexpected_in_csv:
        def _preview(s):
            items = sorted(s)
            return str(items[:10]) + (" ..." if len(items) > 10 else "")

        raise ValueError(
            "CSV county coverage doesn't match dim_county's in-scope set "
            "(excluding Puerto Rico, U.S. Virgin Islands, and synthetic "
            "'Unknown Or Undefined' rows).\n"
            f"Missing from CSV ({len(missing_from_csv)}): "
            f"{_preview(missing_from_csv)}\n"
            f"Unexpected in CSV ({len(unexpected_in_csv)}): "
            f"{_preview(unexpected_in_csv)}"
        )

    bad_counties = set(df["area_fips"]) - known_counties
    bad_regions = set(df["faf_region_id"]) - known_regions
    if bad_counties:
        raise ValueError(
            f"{len(bad_counties)} area_fips in the CSV are not in dim_county "
            f"(would violate the FK): {sorted(bad_counties)[:10]}"
            + (" ..." if len(bad_counties) > 10 else "")
        )
    if bad_regions:
        raise ValueError(
            f"{len(bad_regions)} faf_region_id values in the CSV are not in "
            f"dim_faf_region (would violate the FK): "
            f"{sorted(bad_regions)[:10]}"
            + (" ..." if len(bad_regions) > 10 else "")
        )
    print(
        "Pre-flight check passed: every area_fips and faf_region_id already "
        "exists in dim_county / dim_faf_region."
    )

    # Single real transaction: DELETE is transactional (unlike TRUNCATE,
    # which auto-commits as DDL), so a failed insert rolls back cleanly and
    # leaves the table exactly as it was before this script ran.
    with engine.begin() as conn:
        before_count = conn.execute(
            text(f"SELECT COUNT(*) FROM {TABLE_NAME}")).scalar()
        conn.execute(text(f"DELETE FROM {TABLE_NAME}"))
        df.to_sql(TABLE_NAME, con=conn, if_exists="append", index=False)
        after_count = conn.execute(
            text(f"SELECT COUNT(*) FROM {TABLE_NAME}")).scalar()
        dup_check = conn.execute(
            text(
                f"SELECT COUNT(*) FROM ("
                f"  SELECT area_fips FROM {TABLE_NAME} "
                f"  GROUP BY area_fips HAVING COUNT(*) > 1"
                f") AS dupes"
            )
        ).scalar()

        if after_count != len(df):
            raise RuntimeError(
                f"Row count after load ({after_count}) doesn't match CSV "
                f"({len(df)}) -- rolling back."
            )
        if dup_check:
            raise RuntimeError(
                f"{dup_check} duplicate area_fips after load -- rolling back.")
        # No explicit commit needed -- engine.begin() commits on clean exit
        # and rolls back automatically if any exception was raised above.

    print()
    print("=== LOAD COMPLETE ===")
    print(f"Rows before: {before_count}  |  Rows after: {after_count}")
    print(
        "Verified: row count matches CSV, no duplicate area_fips, "
        "FK references all valid."
    )


if __name__ == "__main__":
    main()
