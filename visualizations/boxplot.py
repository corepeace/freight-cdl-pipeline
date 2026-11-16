"""Compare inbound truck tonnage across FAF destination regions by year.

Question: How does the spread of regional truck tonnage compare across years,
and when do unusually high or low values appear?
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from database import get_data_as_df


def plot_tonnage_by_year(
    regional_tonnage: pd.DataFrame, output_path: Path
) -> None:
    """Save a Seaborn boxplot comparing regional tonnage across years."""
    sns.set_theme(style="whitegrid")
    fig, ax = plt.subplots(figsize=(10, 6))
    # Each box shows how destination-region tonnage is spread within one year.
    # Different colors distinguish years; the x-axis already labels each year.
    sns.boxplot(
        data=regional_tonnage,
        x="year",
        y="tons_thousand",
        hue="year",
        palette="Set2",
        legend=False,
        ax=ax,
    )
    ax.set_title("Inbound Truck Tonnage by Destination Region and Year")
    ax.set_xlabel("Year")
    ax.set_ylabel("Tonnage per destination region (thousand tons)")
    fig.text(
        0.01,
        0.01,
        "Source: BTS Freight Analysis Framework (FAF), via fact_faf.",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(output_path, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    # Ask database.py to read the fact_faf table into a Pandas DataFrame.
    fact_faf = get_data_as_df("fact_faf")

    # Keep only the complete study years and exclude preliminary records.
    fact_faf = fact_faf.loc[
        fact_faf["year"].between(2018, 2023) & ~fact_faf["is_preliminary"]
    ]

    # fact_faf has a row for each commodity, so add those rows together to get
    # one total for each destination region in each year.
    regional_tonnage = (
        fact_faf.groupby(["year", "dms_dest"], as_index=False)["tons_thousand"]
        .sum()
    )

    # describe() calculates common statistics for each year's regional totals.
    # Keep the count and five values that explain a boxplot; omit mean and std.
    yearly_summary = (
        regional_tonnage.groupby("year")["tons_thousand"]
        .describe(percentiles=[0.25, 0.5, 0.75])
        .rename(
            columns={
                "count": "region_count",
                "min": "minimum_tons",
                "25%": "first_quartile_tons",
                "50%": "median_tons",
                "75%": "third_quartile_tons",
                "max": "maximum_tons",
            }
        )
        .drop(columns=["mean", "std"])
        .reset_index()
    )

    output_dir = Path(__file__).parent
    # Save the chart and its matching statistics beside this script.
    plot_tonnage_by_year(
        regional_tonnage,
        output_dir / "inbound_tonnage_boxplot.png",
    )
    yearly_summary.to_csv(
        output_dir / "inbound_tonnage_boxplot_summary.csv",
        index=False,
    )


if __name__ == "__main__":
    main()
