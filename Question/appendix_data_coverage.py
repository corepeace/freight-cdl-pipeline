"""appendix_data_coverage.py — How complete is the data? Coverage behind every number."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from analytics_core import BLUE, GREEN, RED, compute_metro_panel, load_warehouse_tables  # noqa: E402


def main():
    tables = load_warehouse_tables()
    q = tables["qcew"]
    _, top15, _, _ = compute_metro_panel(tables, 2018, 2024, top_n=15, shortlist_k=5)

    q_core = q[(q["industry_code"].isin(["484", "493"])) & (q["year"].between(2018, 2024))]
    supp_by_ind = q_core.groupby("industry_code")["is_suppressed"].mean() * 100.0
    jump_by_ind = (
        q_core[(q_core["is_bal_2024"] == 1) & (q_core["is_naics22_jump"] == 1)]
        .groupby("industry_code")["area_fips"]
        .nunique()
    )
    print("Suppression rate (% of county-year cells) 2018-2024:")
    print(supp_by_ind.round(1))
    print("\nCounties with >2x single-year swing around 2022 NAICS revision (is_naics22_jump = 1):")
    print(jump_by_ind)
    print("\nTop 15 coverage (% of 2024 establishments kept in balanced panel) & flagged jump counties:")
    print(top15[["faf_name", "coverage_pct", "naics22_jump_counties"]].round(1).to_string(index=False))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 5.5))
    supp_by_ind.plot.bar(ax=ax1, color=[BLUE, RED], edgecolor="black", rot=0)
    ax1.set_title("A. BLS Confidentiality Suppression Rate\n(Stored strictly as NULL, never 0)")
    ax1.set_ylabel("Suppressed county-year cells (%)")
    ax1.set_xlabel("BLS QCEW Industry Sector")
    ax1.set_xticklabels(["484 Trucking", "493 Warehousing"])

    t_plot = top15.sort_values("coverage_pct", ascending=True)
    ax2.barh(t_plot["faf_name"], t_plot["coverage_pct"], color=GREEN, edgecolor="black")
    ax2.axvline(80, color=RED, linestyle="--", linewidth=1.4)
    ax2.set_ylim(-1.4, len(t_plot) - 0.3)
    ax2.text(
        78.5, -0.95, "← 80% minimum threshold",
        color=RED, fontsize=8.5, fontweight="bold", ha="right", va="center",
    )
    ax2.set_xlim(0, 108)
    ax2.set_title("B. Top 15 Freight Hubs: 2024 Establishment Coverage")
    ax2.set_xlabel("% of 2024 establishments retained in balanced panel")

    fig.suptitle("How Complete Is the Data? Coverage Behind Every Number (2018–2024)", fontsize=12, fontweight="bold")
    plt.tight_layout()
    out = BASE_DIR / "appendix_data_coverage.png"
    plt.savefig(out, dpi=150)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
