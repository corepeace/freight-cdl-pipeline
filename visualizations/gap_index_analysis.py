"""Freight-Labor Gap Index: SQL for data access, pandas for analysis, charts.

MAIN BUSINESS QUESTION (from gap_index_query.sql)
    Among the 15 FAF regions with the most 2023 inbound truck tonnage, which
    ones saw freight grow faster than their trucking and warehousing
    workforce between 2018 and 2023?

    Why it matters: where freight grows faster than the workforce that moves
    and stores it, carriers, warehouses and CDL training providers may face
    labor pressure. Those regions are worth a closer look.

    Gap Index = tonnage growth % (2018->2023)
        - employment growth % (2018->2023)
      > 0  freight grew faster than jobs   (possible labor pressure)
      < 0  jobs grew faster than freight

SUPPORTING QUESTIONS, ONE PER CHART
    Q1 gap_index_scatter.png - Across all FAF regions, how does freight growth
       compare with workforce growth? Is freight outpacing jobs common or rare?
    Q2 gap_index_bars.png - Among the 15 largest destination regions, which
       have the highest Gap Index, and how reliable is each score (QCEW
       suppression, "Remainder of" regions)?
    Q3 gap_index_trends.png - For the 5 highest scores, did the gap build up
       steadily, or is it driven by a single unusual year?

DATA-QUALITY QUESTION (printed check)
    Q4 Does the pandas calculation give the same top 5 as the team's SQL
       query? It should; this confirms both methods are correct.

How the work is split:
    1. SQL     - join and aggregate the MySQL tables into one small table
                 (one row per region per year) so only ~800 rows come back.
    2. pandas  - reshape, calculate growth rates and the Gap Index, rank
                 regions, and add data-quality flags.
    3. Check   - run the team's own gap_index_query.sql and confirm that pandas
                 gets the same top 5.
    4. Charts  - growth scatter, ranked Gap Index bars, indexed trend lines.

Interpretation limits (see docs/learning-resources/PROJECT_READINGS.md):
    * QCEW suppressed employment is unknown, not zero; SUM() skips it.
      suppressed_pct is reported so each region's numbers can be judged.
    * The Gap Index compares two growth rates. It does not explain why they
      differ, and it is not proof of a driver shortage.

Run from the visualizations folder:
    py gap_index_analysis.py
Requires the views created by gap_index_query.sql to exist in the database.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from sqlalchemy import text

from database import engine

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# Chart colors: one hue per meaning, used the same way in every chart.
FREIGHT_AHEAD = "#eb6834"   # positive Gap Index / tonnage line
LABOR_AHEAD = "#2a78d6"     # negative Gap Index / employment line
CONTEXT = "#c9c8c3"
INK, INK_2, SURFACE = "#0b0b0b", "#52514e", "#fcfcfb"


# =====================================================================
# STEP 1 - SQL: get the data out of MySQL
# =====================================================================
def run_sql(query: str, params: dict | None = None) -> pd.DataFrame:
    """Run any SQL query and return the result as a pandas DataFrame."""
    with engine.connect() as connection:
        return pd.read_sql(text(query), connection, params=params)


# One row per region per year. The two views (from gap_index_query.sql) do
# the heavy aggregation; this query joins them with the region names and a
# count of suppressed QCEW rows, which is a data-quality flag.
REGION_YEAR_SQL = """
WITH suppression AS (
    SELECT
        x.faf_region_id,
        q.year,
        COUNT(*)                                    AS qcew_rows,
        SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END) AS suppressed_rows
    FROM fact_qcew q
    JOIN xwalk_region_county x ON x.area_fips = q.area_fips
    WHERE q.own_code = 5
      AND q.industry_code IN ('484', '493')
    GROUP BY x.faf_region_id, q.year
)
SELECT
    t.faf_region_id,
    r.faf_region_name,
    t.year,
    t.total_tons_thousand,
    l.total_emplvl,
    s.qcew_rows,
    s.suppressed_rows
FROM vw_region_inbound_truck_tons t
JOIN vw_region_labor_annual l
  ON l.faf_region_id = t.faf_region_id AND l.year = t.year
JOIN dim_faf_region r
  ON r.faf_region_id = t.faf_region_id
LEFT JOIN suppression s
  ON s.faf_region_id = t.faf_region_id AND s.year = t.year
WHERE t.year BETWEEN :first_year AND :last_year
ORDER BY t.faf_region_id, t.year
"""


def team_gap_index_query() -> str:
    """Return the main (last) query from the team's gap_index_query.sql."""
    sql_file = (ROOT / "gap_index_query.sql").read_text(encoding="utf-8")
    statements = [s.strip() for s in sql_file.split(";") if s.strip()]
    return statements[-1]


# =====================================================================
# STEP 2 - pandas: analysis
# =====================================================================
def short_name(name: str) -> str:
    """Make FAF region names short enough for chart labels."""
    return (
        " ".join(str(name).replace("_x000D_", "").split())
        .replace(" CFS Area", "")
    )


def compute_gap_index(panel: pd.DataFrame) -> pd.DataFrame:
    """One row per region with 2018/2023 values, growth rates and Gap Index."""
    # pivot: rows = region, columns = (measure, year)
    wide = panel.pivot_table(
        index=["faf_region_id", "region"],
        columns="year",
        values=["total_tons_thousand", "total_emplvl"],
    )
    regions = pd.DataFrame({
        "tons_2018": wide[("total_tons_thousand", 2018)],
        "tons_2023": wide[("total_tons_thousand", 2023)],
        "emplvl_2018": wide[("total_emplvl", 2018)],
        "emplvl_2023": wide[("total_emplvl", 2023)],
    }).reset_index()

    # Same guards as the SQL: growth from zero is undefined.
    regions = regions[(regions["tons_2018"] > 0) &
                      (regions["emplvl_2018"] > 0)]

    regions["tonnage_growth_pct"] = (
        (regions["tons_2023"] - regions["tons_2018"]) /
        regions["tons_2018"] * 100
    )
    regions["employment_growth_pct"] = (
        (regions["emplvl_2023"] - regions["emplvl_2018"])
        / regions["emplvl_2018"] * 100
    )
    regions["gap_index"] = (
        regions["tonnage_growth_pct"] - regions["employment_growth_pct"]
    )

    # Data-quality flags.
    quality = panel.groupby("faf_region_id")[
        ["qcew_rows", "suppressed_rows"]].sum()
    regions = regions.merge(quality, on="faf_region_id", how="left")
    regions["suppressed_pct"] = (
        100 * regions["suppressed_rows"] / regions["qcew_rows"]
    ).round(1)
    regions["is_remainder"] = regions["region"].str.startswith("Remainder of")

    # The business question looks at the 15 biggest destinations in 2023.
    regions["tons_rank_2023"] = regions["tons_2023"].rank(ascending=False)
    regions["in_top15"] = regions["tons_rank_2023"] <= 15
    return regions.sort_values("gap_index", ascending=False)


def indexed_trends(panel: pd.DataFrame, region_ids) -> pd.DataFrame:
    """Tons and employment for chosen regions, indexed to 2018 = 100."""
    subset = panel[panel["faf_region_id"].isin(region_ids)].copy()
    base = subset[subset["year"] == 2018].set_index("faf_region_id")
    for column in ("total_tons_thousand", "total_emplvl"):
        subset[column + "_idx"] = (
            subset[column] / subset["faf_region_id"].map(base[column]) * 100
        )
    return subset


# =====================================================================
# STEP 3 - check pandas against the team's SQL
# =====================================================================
def check_against_sql(regions: pd.DataFrame) -> pd.DataFrame:
    """Confirm pandas reproduces gap_index_query.sql's top 5."""
    sql_top5 = run_sql(team_gap_index_query())
    pandas_top5 = (
        regions[regions["in_top15"]]
        .nlargest(5, "gap_index")[["faf_region_id", "gap_index"]]
        .assign(gap_index=lambda d: d["gap_index"].round(1))
    )
    comparison = sql_top5[
        ["faf_region_id", "faf_region_name", "gap_index"]
    ].merge(
        pandas_top5,
        on="faf_region_id",
        how="outer",
        suffixes=("_sql", "_pandas"),
    )
    comparison["match"] = (
        (comparison["gap_index_sql"] -
         comparison["gap_index_pandas"]).abs() < 0.11
    )
    return comparison


# =====================================================================
# STEP 4 - charts
# =====================================================================
def style(ax, title, subtitle):
    ax.set_title(f"{title}\n", loc="left", fontsize=12,
                 fontweight="bold", color=INK)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9, color=INK_2)
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(CONTEXT)
    ax.tick_params(colors=INK_2, length=0)
    ax.grid(color="#e6e5e0", linewidth=0.8)
    ax.set_axisbelow(True)


def plot_growth_scatter(regions: pd.DataFrame, path: Path) -> None:
    """Employment growth vs tonnage growth; above the diagonal = gap > 0."""
    fig, ax = plt.subplots(figsize=(11, 8), facecolor=SURFACE)
    others = regions[~regions["in_top15"]]
    top = regions[regions["in_top15"]]

    ax.scatter(others["employment_growth_pct"], others["tonnage_growth_pct"],
               s=18, color=CONTEXT, label="Other regions", zorder=2)
    colors = top["gap_index"].gt(0).map({True: FREIGHT_AHEAD,
                                         False: LABOR_AHEAD})
    sizes = 40 + 260 * top["tons_2023"] / top["tons_2023"].max()
    ax.scatter(top["employment_growth_pct"], top["tonnage_growth_pct"],
               s=sizes, color=colors, edgecolor=SURFACE, linewidth=2,
               zorder=3)
    # Fix the view to the data first, so the diagonal doesn't stretch it.
    x_lim, y_lim = ax.get_xlim(), ax.get_ylim()

    # Label only the extremes (2 highest, 3 lowest Gap Index); all 15 are
    # named in the bar chart. Alternate offsets so neighbours don't collide.
    ranked = top.sort_values("gap_index", ascending=False)
    to_label = pd.concat([ranked.head(2), ranked.tail(3)])
    for i, (_, row) in enumerate(to_label.iterrows()):
        ax.annotate(short_name(row["region"]),
                    (row["employment_growth_pct"], row["tonnage_growth_pct"]),
                    xytext=(8, 14 if i % 2 == 0 else -18),
                    textcoords="offset points", fontsize=8, color=INK,
                    arrowprops={"arrowstyle": "-", "color": INK_2,
                                "linewidth": 0.6})

    # The y = x line: on it, freight and jobs grew at the same rate.
    low, high = min(x_lim[0], y_lim[0]), max(x_lim[1], y_lim[1])
    ax.plot([low, high], [low, high], color=INK_2, linewidth=1,
            linestyle="--", zorder=1)
    ax.set_xlim(x_lim)
    ax.set_ylim(y_lim)
    ax.text(0.98, 0.03, "below line: jobs grew faster than freight",
            transform=ax.transAxes, ha="right", fontsize=9, color=LABOR_AHEAD)
    ax.text(0.02, 0.97, "above line: freight grew faster than jobs",
            transform=ax.transAxes, va="top", fontsize=9, color=FREIGHT_AHEAD)
    ax.axhline(0, color=CONTEXT, linewidth=1)
    ax.axvline(0, color=CONTEXT, linewidth=1)

    style(ax, "Freight growth vs workforce growth, 2018 to 2023",
          "Each dot is a FAF region. Colored = 15 largest by 2023 inbound "
          "truck tons (dot size = 2023 tons); the extremes are labeled.")
    ax.set_xlabel("Trucking + warehousing employment growth (%)", color=INK_2)
    ax.set_ylabel("Inbound truck tonnage growth (%)", color=INK_2)
    fig.text(0.01, 0.0, "Sources: BTS FAF, BLS QCEW (NAICS 484+493, private). "
             "Suppressed QCEW values are excluded from employment sums.",
             fontsize=8, color=INK_2)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_gap_bars(regions: pd.DataFrame, path: Path) -> None:
    """Ranked Gap Index for the top-15 regions, with data-quality notes."""
    top = regions[regions["in_top15"]].sort_values("gap_index")
    fig, ax = plt.subplots(figsize=(11, 7), facecolor=SURFACE)
    colors = top["gap_index"].gt(0).map({True: FREIGHT_AHEAD,
                                         False: LABOR_AHEAD})
    labels = [short_name(name) for name in top["region"]]
    ax.barh(labels, top["gap_index"], color=colors, height=0.7)
    ax.axvline(0, color=INK_2, linewidth=1)

    # Note quality issues beside each bar so readers can weigh them.
    for y, (_, row) in enumerate(top.iterrows()):
        note = (
            f"{row['gap_index']:+.1f} pts · "
            f"{row['suppressed_pct']:.0f}% suppressed"
        )
        if row["is_remainder"]:
            note += " · remainder region"
        # Notes sit right of the bar end (positive) or right of zero
        # (negative), so they never run into the region names.
        x = max(row["gap_index"], 0) + 1
        ax.text(x, y, note, va="center", ha="left", fontsize=8, color=INK_2)

    style(ax, "Freight-Labor Gap Index, 15 largest destination regions",
          "Tonnage growth % minus employment growth %, 2018 to 2023. "
          "Orange = freight grew faster than jobs.")
    ax.grid(axis="y", visible=False)
    # Leave room on the right for the text notes.
    span = top["gap_index"].max() - top["gap_index"].min()
    ax.set_xlim(top["gap_index"].min() - span * 0.05,
                max(top["gap_index"].max(), 0) + span * 0.6)
    ax.set_xlabel("Gap Index (percentage points)", color=INK_2)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_indexed_trends(trends: pd.DataFrame, regions: pd.DataFrame,
                        path: Path) -> None:
    """Small multiples: tons vs employment, both indexed to 2018 = 100."""
    order = regions.set_index("faf_region_id").loc[
        trends["faf_region_id"].unique()
    ].sort_values("gap_index", ascending=False)
    fig, axes = plt.subplots(1, len(order), figsize=(4 * len(order), 4.2),
                             sharey=True, facecolor=SURFACE)
    for ax, (region_id, row) in zip(axes, order.iterrows()):
        data = trends[trends["faf_region_id"] == region_id]
        ax.plot(data["year"], data["total_tons_thousand_idx"],
                color=FREIGHT_AHEAD, linewidth=2, label="Inbound truck tons")
        ax.plot(data["year"], data["total_emplvl_idx"],
                color=LABOR_AHEAD, linewidth=2, label="Employment")
        ax.axhline(100, color=CONTEXT, linewidth=1)
        style(ax, short_name(row["region"]),
              f"Gap Index {row['gap_index']:+.1f} pts")
        ax.title.set_fontsize(10)
        ax.set_xticks([2018, 2020, 2023])
    axes[0].set_ylabel("Index (2018 = 100)", color=INK_2)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=2, frameon=False,
               fontsize=9)
    fig.suptitle("Highest 5 Gap Index scores among the 15 largest regions: "
                 "freight vs jobs since 2018",
                 x=0.01, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# =====================================================================
def main() -> None:
    # STEP 1 - SQL
    panel = run_sql(REGION_YEAR_SQL, {"first_year": 2018, "last_year": 2023})
    panel["region"] = panel["faf_region_name"].map(short_name)
    print(f"SQL returned {len(panel)} rows "
          f"({panel['faf_region_id'].nunique()} regions x "
          f"{panel['year'].nunique()} years)\n")

    # STEP 2 - pandas
    regions = compute_gap_index(panel)
    top15 = regions[regions["in_top15"]]
    print("Gap Index summary, top-15 tonnage regions (pandas describe):")
    print(top15[["tonnage_growth_pct", "employment_growth_pct",
                 "gap_index", "suppressed_pct"]].describe().round(1), "\n")

    # STEP 3 - check
    comparison = check_against_sql(regions)
    print("pandas vs gap_index_query.sql (top 5):")
    print(comparison.to_string(index=False), "\n")
    print("All match:", bool(comparison["match"].all()), "\n")

    # STEP 4 - charts + table
    plot_growth_scatter(regions, HERE / "gap_index_scatter.png")
    plot_gap_bars(regions, HERE / "gap_index_bars.png")
    top5_ids = top15.nlargest(5, "gap_index")["faf_region_id"]
    plot_indexed_trends(indexed_trends(panel, top5_ids), regions,
                        HERE / "gap_index_trends.png")
    regions.to_csv(HERE / "gap_index_regions.csv", index=False)
    print("Saved gap_index_scatter.png, gap_index_bars.png, "
          "gap_index_trends.png, gap_index_regions.csv")


if __name__ == "__main__":
    main()
