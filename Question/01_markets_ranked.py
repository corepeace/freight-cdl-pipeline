"""01_markets_ranked.py — Where hiring stayed closest to freight (15 biggest hubs)."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from analytics_core import GRAY, GREEN, RED, compute_metro_panel, load_warehouse_tables  # noqa: E402


def main():
    tables = load_warehouse_tables()
    metros, top15, us_stats, _ = compute_metro_panel(tables, 2018, 2024, top_n=15, shortlist_k=5)

    # Show all 6 markets beating U.S. benchmark in green? Keep strict Top-5 shortlist + 6th selective note
    top15 = top15.sort_values("gap_log_pts", ascending=False).set_index("faf_name")
    us_gap = us_stats["us_gap_log"]

    print("=== 01. 15 BIGGEST WAREHOUSABLE FREIGHT MARKETS (2018-2024, MODES 1+2+5) ===")
    print(
        top15[
            ["tonnage_rank", "tons_k_end", "rail_intermodal_share_pct", "tons_log_pct", "emp_log_pct", "gap_log_pts", "is_shortlist"]
        ].round(1).to_string()
    )
    print(f"\nU.S. Hiring vs. Freight Gap: {us_gap:.1f} log pts")

    print("\n=== SENSITIVITY CHECK: TOP 10 vs. TOP 15 vs. TOP 20 ===")
    tot = metros["tons_k_end"].sum()
    for n in (10, 15, 20):
        sub = metros[metros["tonnage_rank"] <= n]
        leaders = sub[sub["gap_log_pts"] >= us_gap].sort_values("gap_log_pts", ascending=False).head(5)
        l_str = ", ".join(f"{r['faf_name']} ({r['gap_log_pts']:+.1f})" for _, r in leaders.iterrows())
        print(f"Top {n:2d}: {sub['tons_k_end'].sum()/tot*100:4.1f}% of metro tons (min {sub['tons_k_end'].min()/1000:4.1f}M) | Top 5: {l_str}")

    import matplotlib.patches as mpatches

    colors = top15.apply(
        lambda r: GREEN if r["is_shortlist"] else ("#86EFAC" if r["gap_log_pts"] >= us_gap else GRAY),
        axis=1,
    )
    fig, ax = plt.subplots(figsize=(10.5, 6.4))
    top15["gap_log_pts"].plot.barh(ax=ax, color=colors, edgecolor="black", legend=False)
    ax.invert_yaxis()
    ax.axvline(0, color="black", linewidth=1)
    ax.axvline(us_gap, color=RED, linestyle="--", linewidth=1.4)
    for i, v in enumerate(top15["gap_log_pts"]):
        ax.text(v - 0.8, i, f"{v:.1f}", va="center", ha="right", fontsize=8.5)
    ax.set_title(
        "Where Hiring Stayed Closest to Freight: The 15 Biggest Markets, 2018–2024\n"
        "(Warehousable inter-zone freight: truck + rail + intermodal)",
        fontsize=11.5, fontweight="bold",
    )
    ax.set_xlabel("Hiring vs. Freight Gap (log pts: freight growth − job growth)")
    ax.set_ylabel("")
    ax.set_xlim(top15["gap_log_pts"].min() - 8, 2)
    handles = [
        mpatches.Patch(facecolor=GREEN, edgecolor="black", label="Top 5 Shortlist (closest to freight)"),
        mpatches.Patch(facecolor="#86EFAC", edgecolor="black", label="Also beats U.S. benchmark (Chicago)"),
        mpatches.Patch(facecolor=GRAY, edgecolor="black", label="Below U.S. benchmark"),
        plt.Line2D([], [], color=RED, linestyle="--", linewidth=1.4, label=f"U.S. average ({us_gap:.1f} pts)"),
    ]
    ax.legend(handles=handles, loc="upper left", fontsize=8.5, frameon=True)
    plt.tight_layout()
    out = BASE_DIR / "01_markets_ranked.png"
    plt.savefig(out, dpi=150)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
