"""Recreate the Power BI "Region trends" page with pandas + matplotlib.

Charts (all by year and FAF region, 2018-2023):
  1. Total Annual Wages   - QCEW total_annual_wages, NAICS 484+493, private
  2. Total Tons           - FAF inbound truck tons (tons_thousand) by dms_dest
  3. Ratio of Tons to Wages = Total Tons / Total Annual Wages
  4. Summary table with Ratio Change Over Time (ratio 2023 - ratio 2018)

Project context: the pipeline compares freight demand (FAF inbound truck
tonnage) with freight labor (QCEW trucking 484 + warehousing 493) by FAF
region. The Gap Index (gap_index_query.sql) compares their growth rates; this
page compares tonnage with wages. The measures follow the same logic as the
views in gap_index_query.sql.

Interpretation limits (see docs/learning-resources/PROJECT_READINGS.md):
  * QCEW suppressed wages are unknown, not zero. SUM() skips them, so regional
    wages are undercounts and ratios are inflated where suppression is high.
    The summary CSV reports suppressed_pct for each region so you can check.
  * Wages are nominal dollars, so part of any 2018-2023 ratio decline is
    wage inflation, not a change in freight per worker.
  * A high ratio flags a region to look into. It is not proof of a labor
    shortage.
The Power BI page draws all ~130 regions in different colors, which can't be
read. Here the top N regions by 2023 tonnage get colors, and the rest are
thin gray context lines. Each region keeps the same color in every chart.

Run from the freight-cdl-pipeline folder:
    python visualizations/region_trends.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

from database import get_data_as_df

YEARS = range(2018, 2024)
TOP_N = 8  # number of highlighted regions (max 8 = palette size)

# Categorical palette, fixed order (slot 1 = biggest 2023 tonnage region).
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100",
           "#e87ba4", "#008300", "#6250d6", "#e34948"]
CONTEXT_GRAY = "#c9c8c3"
INK = "#0b0b0b"
INK_2 = "#52514e"
SURFACE = "#fcfcfb"


# ---------------------------------------------------------------- data
def load_region_year() -> pd.DataFrame:
    """Return one row per (region, year) with tons, wages and their ratio."""
    regions = get_data_as_df("dim_faf_region")

    # Freight: inbound truck tons per destination region per year.
    faf = get_data_as_df(
        "fact_faf", "WHERE is_preliminary = 0 AND year BETWEEN 2018 AND 2023"
    )
    tons = (
        faf.groupby(["dms_dest", "year"], as_index=False)[
            "tons_thousand"].sum()
        .rename(columns={"dms_dest": "faf_region_id",
                         "tons_thousand": "total_tons"})
    )

    # Labor: QCEW wages summed over the counties mapped to each region.
    qcew = get_data_as_df(
        "fact_qcew",
        "WHERE own_code = 5 AND industry_code IN ('484', '493') "
        "AND year BETWEEN 2018 AND 2023",
    )
    xwalk = get_data_as_df("xwalk_region_county")
    # Same idea as suppressed_coverage_check.sql: count suppressed QCEW rows
    # so a region's wage total can be judged for completeness.
    wages = (
        qcew.merge(xwalk, on="area_fips")
        .groupby(["faf_region_id", "year"], as_index=False)
        .agg(total_annual_wages=("total_annual_wages", "sum"),
             qcew_rows=("is_suppressed", "size"),
             suppressed_rows=("is_suppressed", "sum"),
             counties=("area_fips", "nunique"))
    )

    df = (
        tons.merge(wages, on=["faf_region_id", "year"], how="outer")
        .merge(regions, on="faf_region_id", how="left")
    )
    # Some names carry an Excel carriage-return artifact ("_x000D_").
    df["region"] = (
        df["faf_region_name"].fillna(df["faf_region_id"])
        .str.replace("_x000D_", "", regex=False)
        .str.replace(r"\s+", " ", regex=True).str.strip()
    )
    # Same as Power BI's DIVIDE(): blank instead of an error when wages are 0.
    df["ratio"] = df["total_tons"] / df["total_annual_wages"].where(
        df["total_annual_wages"] > 0
    )
    return df


def build_summary(df: pd.DataFrame) -> pd.DataFrame:
    """The table visual: totals over all years plus the 2018->2023 change."""
    summary = df.groupby("region", as_index=False).agg(
        total_tons=("total_tons", "sum"),
        total_annual_wages=("total_annual_wages", "sum"),
        qcew_rows=("qcew_rows", "sum"),
        suppressed_rows=("suppressed_rows", "sum"),
        counties=("counties", "max"),
    )
    summary["ratio"] = summary["total_tons"] / summary["total_annual_wages"]
    summary["suppressed_pct"] = (
        100 * summary["suppressed_rows"] / summary["qcew_rows"]
    ).round(1)

    by_year = df.pivot_table(index="region", columns="year", values="ratio")
    summary["ratio_change_2018_2023"] = summary["region"].map(
        by_year.get(2023) - by_year.get(2018)
    )
    columns = ["region", "total_tons", "total_annual_wages", "ratio",
               "ratio_change_2018_2023", "counties", "suppressed_pct"]
    return summary[columns].sort_values("ratio_change_2018_2023",
                                        ascending=False)


# ---------------------------------------------------------------- charts
def color_map(df: pd.DataFrame) -> dict:
    """Give the top-N regions by 2023 tonnage a fixed palette color."""
    top = (
        df[df["year"] == 2023].nlargest(TOP_N, "total_tons")["region"].tolist()
    )
    return {region: PALETTE[i] for i, region in enumerate(top)}


def style_axis(ax, title, subtitle, fmt):
    ax.set_title(f"{title}\n", loc="left", fontsize=12,
                 fontweight="bold", color=INK)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes,
            fontsize=9, color=INK_2)
    ax.yaxis.set_major_formatter(FuncFormatter(fmt))
    ax.set_xticks(list(YEARS))
    ax.grid(axis="y", color="#e6e5e0", linewidth=0.8)
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(CONTEXT_GRAY)
    ax.tick_params(colors=INK_2, length=0)


def line_chart(ax, df, value, colors, title, fmt):
    wide = df.pivot_table(index="year", columns="region", values=value)
    # Gray context lines first, highlighted regions on top.
    for region in wide.columns:
        if region not in colors:
            ax.plot(wide.index, wide[region], color=CONTEXT_GRAY,
                    linewidth=0.7, alpha=0.6, zorder=1)
    for region, color in colors.items():
        if region in wide:
            ax.plot(wide.index, wide[region], color=color, linewidth=2,
                    label=region, zorder=3)
    style_axis(ax, title, "by year and region (top regions by 2023 tons "
               "highlighted, others in gray)", fmt)


def plot_page(df: pd.DataFrame, output_path: Path) -> None:
    colors = color_map(df)
    fig, axes = plt.subplots(3, 1, figsize=(11, 14), facecolor=SURFACE)

    line_chart(axes[0], df, "total_annual_wages", colors, "Total Annual Wages",
               lambda v, _: f"${v / 1e9:,.0f}bn")
    line_chart(axes[1], df, "total_tons", colors, "Total Tons",
               lambda v, _: f"{v / 1e3:,.0f}M")  # tons_thousand -> M tons
    line_chart(axes[2], df, "ratio", colors, "Ratio of Tons to Wages",
               lambda v, _: f"{v:.5f}")
    axes[1].set_ylabel("Inbound truck tons (millions)", color=INK_2)
    axes[2].set_ylabel("Thousand tons per wage dollar", color=INK_2)

    # A few regions are small pieces of a metro split across states (e.g.
    # the PA part of New York is only Pike County, PA; the DC part is only
    # DC and is also ~42% suppressed). They have little recorded trucking
    # payroll but large inbound tonnage, so their ratios are ~100x
    # the rest and flatten the chart. Clip the axis at the 99th percentile
    # and name the regions that run off the top.
    cap = df["ratio"].quantile(0.99) * 1.1
    axes[2].set_ylim(0, cap)
    clipped = sorted(df.loc[df["ratio"] > cap, "region"].unique())
    if clipped:
        axes[2].text(0, -0.16, "Above axis range (not shown): "
                     + "; ".join(clipped), transform=axes[2].transAxes,
                     fontsize=8, color=INK_2, wrap=True)

    # One shared legend: color follows the region in every chart.
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=2, frameon=False,
               fontsize=9, labelcolor=INK, bbox_to_anchor=(0.5, 0.02))
    fig.text(0.01, 0.0, "Sources: BTS FAF (fact_faf), BLS QCEW (fact_qcew) "
             "NAICS 484+493, private. Wages are nominal and exclude "
             "BLS-suppressed county rows (unknown, not zero).",
             fontsize=8, color=INK_2)
    fig.tight_layout(rect=(0, 0.09, 1, 1), h_pad=3)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- main
def main() -> None:
    output_dir = Path(__file__).parent
    df = load_region_year()

    plot_page(df, output_dir / "region_trends.png")

    summary = build_summary(df)
    summary.to_csv(output_dir / "region_trends_summary.csv", index=False)

    print(summary.head(15).to_string(index=False, formatters={
        "total_tons": "{:,.1f}".format,
        "total_annual_wages": "${:,.0f}".format,
        "ratio": "{:.8f}".format,
        "ratio_change_2018_2023": "{:.10f}".format,
        "counties": "{:.0f}".format,
        "suppressed_pct": "{:.1f}%".format,
    }))


if __name__ == "__main__":
    main()
