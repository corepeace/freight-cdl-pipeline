"""
ANLY 615 - CDL Training-Market Opportunity Screen

MAIN BUSINESS QUESTION
    Which five FAF regions should be prioritized for further research into
    possible CDL training markets, based on the 15 highest screening scores?

SUPPORTING QUESTIONS
    1. Which regions rank highly across trucking employment and freight
       activity?
    2. Did trucking employment and inbound truck tonnage grow from 2018
       to 2023?
    3. How much QCEW employment data was suppressed in each region?

SCORING
    For each eligible FAF region, calculate an ascending percentile rank for:
      - private trucking employment (NAICS 484) in 2023
      - trucking employment growth from 2018 to 2023
      - inbound truck tonnage in 2023
      - inbound truck tonnage growth from 2018 to 2023
    The opportunity score is the equal-weight average of those four
    percentiles.
    The chart highlights the five highest scores among the top 15.

LIMITATION
    This is a screening score, not proof that a region needs a CDL school or
    that a school would be viable. The data does not include existing school
    capacity, enrollment, completions, or unmet training demand. Suppression
    counts are shown as a data-quality note; they are not part of the score.

LEARNING CONNECTION
    This script reads and executes cdl_school_opportunity_query.sql against
    the project MySQL database, then uses pandas and Matplotlib to present the
    returned results. It reads DB settings from CrossWalk/aiven_config.env or
    DB_* environment variables. See docs/learning-resources/PROJECT_READINGS.md
    for the course connections.
"""

import os
from pathlib import Path
import ssl

import matplotlib.pyplot as plt
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine


BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
SQL_FILE = PROJECT_DIR / "cdl_school_opportunity_query.sql"
DB_CONFIG_FILE = PROJECT_DIR / "CrossWalk" / "aiven_config.env"
DB_VAR_NAMES = ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME")

CHART_FILE = BASE_DIR / "best_5_cdl_school_opportunity.png"
RESULTS_FILE = BASE_DIR / "best_5_cdl_school_opportunity.csv"


def build_engine() -> Engine:
    """Create the MySQL connection using the project's existing credentials."""
    if DB_CONFIG_FILE.is_file():
        already_set = [name for name in DB_VAR_NAMES if os.getenv(name)]
        if already_set:
            print(
                f"Note: {already_set} are already set in the environment and "
                "will take precedence over the values in aiven_config.env."
            )
        load_dotenv(DB_CONFIG_FILE)

    settings = {name: os.getenv(name) for name in DB_VAR_NAMES}
    missing = [name for name, value in settings.items() if not value]
    if missing:
        raise RuntimeError(
            f"Missing database settings: {missing}. Set them as environment "
            f"variables or add them to {DB_CONFIG_FILE}."
        )

    try:
        port = int(settings["DB_PORT"])
    except ValueError as exc:
        raise ValueError("DB_PORT must be a number.") from exc

    # Match the existing Aiven loaders: use TLS without CA verification.
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    url = URL.create(
        drivername="mysql+pymysql",
        username=settings["DB_USER"],
        password=settings["DB_PASSWORD"],
        host=settings["DB_HOST"],
        port=port,
        database=settings["DB_NAME"],
    )
    return create_engine(
        url,
        connect_args={"ssl": ssl_context},
        pool_pre_ping=True,
    )


def build_opportunity_table() -> pd.DataFrame:
    """Run the SQL query and prepare its results for plotting."""
    if not SQL_FILE.is_file():
        raise FileNotFoundError(f"Could not find SQL query file: {SQL_FILE}")

    query = text(SQL_FILE.read_text(encoding="utf-8"))
    engine = build_engine()
    try:
        with engine.connect() as connection:
            top15 = pd.read_sql_query(query, connection)
    finally:
        engine.dispose()

    if top15.empty:
        raise ValueError("The SQL query returned no regions to plot.")

    top15["faf_region_id"] = top15["faf_region_id"].astype(str).str.zfill(3)
    top15["truck_tons_2023"] = top15.pop("truck_tons_thousand_2023")
    for year in (2018, 2023):
        top15[f"suppressed_pct_{year}"] = (
            100 * top15[f"suppressed_{year}"] / top15[f"qcew_rows_{year}"]
        )

    # The SQL query already returns rows in descending score order.
    top15["score_rank"] = range(1, len(top15) + 1)
    top15["shortlist"] = top15["score_rank"].le(5)
    return top15


def plot_opportunity_scores(top15: pd.DataFrame) -> None:
    """Save and show the ranked chart with its top five scores highlighted."""
    # barh draws the first row at the bottom, so reverse the ranking for
    # display.
    chart_data = top15.sort_values("opportunity_score", ascending=True)
    colors = chart_data["shortlist"].map(
        {True: "seagreen", False: "lightgray"}
    )

    fig, ax = plt.subplots(figsize=(11, 7))
    bars = ax.barh(
        chart_data["faf_region_name"],
        chart_data["opportunity_score"],
        color=colors,
        edgecolor="black",
    )
    for bar, score in zip(bars, chart_data["opportunity_score"]):
        ax.text(score + 1, bar.get_y() + bar.get_height() / 2,
                f"{score:.1f}", va="center", fontsize=8)

    ax.set_xlim(0, 100)
    ax.set_xlabel("Opportunity screening score (average percentile, 0-100)")
    ax.set_ylabel("")
    ax.set_title(
        "FAF Regions for CDL Training-Market Follow-Up\n"
        "(green = top five; gray = remaining top-15 regions)"
    )
    fig.text(
        0.01,
        0.01,
        "Screening score only; it does not measure school supply "
        "or prove market viability.",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(CHART_FILE, dpi=150, bbox_inches="tight")
    plt.show()
    plt.close(fig)


def main() -> None:
    top15 = build_opportunity_table()

    # Print the chart's supporting values, including the suppression note.
    print("Top 15 FAF regions by CDL training-market screening score")
    print(
        top15[
            [
                "score_rank",
                "faf_region_name",
                "opportunity_score",
                "employment_2023",
                "employment_growth_pct",
                "truck_tons_2023",
                "freight_growth_pct",
                "suppressed_pct_2018",
                "suppressed_pct_2023",
                "shortlist",
            ]
        ]
        .round(1)
        .to_string(index=False)
    )

    top15.to_csv(RESULTS_FILE, index=False)
    print(f"\nSaved table: {RESULTS_FILE}")
    plot_opportunity_scores(top15)
    print(f"Saved chart: {CHART_FILE}")


if __name__ == "__main__":
    main()
