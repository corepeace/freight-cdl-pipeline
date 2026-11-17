"""Histogram of 2023 truck freight volume across FAF destination regions.

FAF (Freight Analysis Framework) estimates freight shipments between U.S.
regions. Inbound tonnage here means truck freight delivered to a destination
region, measured in thousands of tons.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from database import get_data_as_df


def plot_tonnage_distribution(
    regional_tonnage: pd.DataFrame, output_path: str
) -> None:
    """Save a histogram of regional 2023 truck tonnage."""
    _, ax = plt.subplots(figsize=(8, 5))
    # Each bar counts how many regions fall within a tonnage range.
    regional_tonnage["tons_thousand"].plot(
        kind="hist",
        bins=10,
        color="skyblue",
        edgecolor="black",
        ax=ax,
    )
    ax.set_title("2023 Inbound Truck Tonnage by FAF Region")
    ax.set_xlabel("Inbound truck tonnage (thousand tons)")
    ax.set_ylabel("Number of regions")
    plt.savefig(output_path, bbox_inches="tight")
    plt.close()


def summarize_tonnage(regional_tonnage: pd.DataFrame) -> pd.DataFrame:
    """Return descriptive statistics and skew for regional tonnage."""
    values = regional_tonnage["tons_thousand"]
    # describe() gives common summary measures; skew describes the
    # distribution's asymmetry, such as a few regions having much higher
    # totals than most.
    summary = values.describe().to_frame("tons_thousand")
    summary.loc["skew"] = values.skew()
    summary.index.name = "statistic"
    return summary.reset_index()


def main() -> None:
    # Read the freight fact table through the project's shared database helper.
    fact_faf = get_data_as_df("fact_faf")

    # Use completed 2023 records, then add all commodity rows for each region.
    # This leaves one total inbound truck-tonnage value per destination region.
    regional_tonnage = (
        fact_faf.loc[fact_faf["year"].eq(2023) & ~fact_faf["is_preliminary"]]
        .groupby("dms_dest", as_index=False)["tons_thousand"]
        .sum()
    )

    output_dir = Path(__file__).parent
    # Save the histogram, a statistics table, and the five highest-tonnage
    # regions.
    plot_tonnage_distribution(
        regional_tonnage,
        str(output_dir / "inbound_tonnage_histogram.png"),
    )
    summarize_tonnage(regional_tonnage).to_csv(
        output_dir / "inbound_tonnage_histogram_summary.csv",
        index=False,
    )
    # Rename the database key to make its meaning clear in the output CSV.
    regional_tonnage.nlargest(5, "tons_thousand").rename(
        columns={"dms_dest": "faf_region_id"}
    ).to_csv(
        output_dir / "top_5_inbound_tonnage_regions.csv",
        index=False,
    )


if __name__ == "__main__":
    main()
