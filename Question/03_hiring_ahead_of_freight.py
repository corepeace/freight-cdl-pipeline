"""03_hiring_ahead_of_freight.py — Markets where hiring ran furthest ahead of freight."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from analytics_core import GREEN, RED, compute_metro_panel, load_warehouse_tables  # noqa: E402


def main():
    tables = load_warehouse_tables()
    _, top15, us_stats, _ = compute_metro_panel(tables, 2018, 2024, top_n=15, shortlist_k=5)
    us_gap = us_stats["us_gap_log"]

    df = top15.sort_values("gap_log_pts", ascending=True).reset_index(drop=True)
    df["tier_label"] = df["gap_log_pts"].apply(
        lambda g: "Selective entry (beats U.S. benchmark)" if g >= us_gap else "High labor competition (below U.S. benchmark)"
    )
    print("=== 03. HIRING AHEAD OF FREIGHT (TOP 15, MOST NEGATIVE FIRST) ===")
    print(df[["faf_name", "tons_log_pct", "emp_log_pct", "gap_log_pts", "tier_label"]].round(1).to_string(index=False))

    line_colors = df["gap_log_pts"].apply(lambda g: GREEN if g >= us_gap else RED)
    fig, ax = plt.subplots(figsize=(10.5, 6.5))
    ax.hlines(df["faf_name"], df["tons_log_pct"], df["emp_log_pct"], colors=line_colors, linewidth=5, alpha=0.6)
    ax.scatter(df["tons_log_pct"], df["faf_name"], color="#2563EB", s=70, label="Warehousable freight growth (log %)", zorder=3)
    ax.scatter(df["emp_log_pct"], df["faf_name"], color="black", s=70, label="Trucking & warehousing job growth (log %)", zorder=3)

    for i, r in df.iterrows():
        ax.text(r["emp_log_pct"] + 1.2, i, f"gap {r['gap_log_pts']:.0f}", va="center", fontsize=8)
    ax.axvline(0, color="black", linewidth=0.8)
    handles, labels = ax.get_legend_handles_labels()
    handles += [
        plt.Line2D([], [], color=RED, linewidth=5, alpha=0.6),
        plt.Line2D([], [], color=GREEN, linewidth=5, alpha=0.6),
    ]
    labels += [f"Below U.S. benchmark (< {us_gap:.1f} pts)", f"Beats U.S. benchmark (>= {us_gap:.1f} pts)"]
    ax.legend(handles, labels, loc="upper right", fontsize=8)
    ax.set_title(
        "Markets Where Hiring Ran Furthest Ahead of Freight, 2018–2024\n"
        f"(Longer bars = wider hiring surge vs. warehousable freight; U.S. avg gap = {us_gap:.1f} pts)",
        fontsize=10.8, fontweight="bold",
    )
    ax.set_xlabel("6-Year Log Growth 2018–2024 (%)")
    ax.set_xlim(-12, float(df["emp_log_pct"].max()) + 12)
    plt.tight_layout()
    out = BASE_DIR / "03_hiring_ahead_of_freight.png"
    plt.savefig(out, dpi=150)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
