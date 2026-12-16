"""02_hiring_vs_freight.py — Freight was flat, hiring boomed across U.S. metros."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from analytics_core import BLUE, GRAY, GREEN, RED, compute_metro_panel, load_warehouse_tables  # noqa: E402


def main():
    tables = load_warehouse_tables()
    metros, _, us_stats, _ = compute_metro_panel(tables, 2018, 2024, top_n=15, shortlist_k=5)
    us_gap = us_stats["us_gap_log"]

    def _color(r):
        if r["is_shortlist"]:
            return GREEN
        if r["is_top_n"]:
            return GREEN if r["gap_log_pts"] >= us_gap else RED
        if r["gap_log_pts"] > 0:
            return BLUE
        return GRAY

    metros["color"] = metros.apply(_color, axis=1)
    above = metros[metros["gap_log_pts"] > 0].sort_values("gap_log_pts", ascending=False)
    pos_f = (above["tons_log_pct"] > 0).sum()
    print(f"Above parity: {len(above)} of {len(metros)} metros ({pos_f} with growing freight, {len(above)-pos_f} where both shrank)")
    print(above[["faf_name", "tonnage_rank", "tons_k_end", "tons_log_pct", "emp_log_pct", "gap_log_pts"]].round(1).to_string(index=False))

    fig, ax = plt.subplots(figsize=(11.5, 7))
    for col, alpha, z in [(GRAY, 0.55, 2), (BLUE, 0.85, 3), (RED, 0.85, 4), (GREEN, 0.95, 5)]:
        sub = metros[metros["color"] == col]
        ax.scatter(
            sub["emp_log_pct"],
            sub["tons_log_pct"],
            c=col,
            s=sub["tons_k_end"] / 180 + 20,
            alpha=alpha,
            edgecolor="black",
            linewidth=0.8,
            zorder=z,
        )

    lo, hi = -30, max(95, float(metros["emp_log_pct"].max()) + 8)
    ax.plot([lo, hi], [lo, hi], "k--", linewidth=1.1, zorder=1)
    ax.fill_between([lo, hi], [lo, hi], 30, color=BLUE, alpha=0.05, zorder=0)
    ax.axhline(0, color="#64748B", linestyle=":", linewidth=0.9)
    ax.axvline(0, color="#64748B", linestyle=":", linewidth=0.9)
    ax.set_xlim(lo, hi)
    ax.set_ylim(-16, 22)

    labels = metros[metros["is_top_n"] | (metros["gap_log_pts"] > 3.8)]
    offsets = {
        "Chicago IL-IN-WI (IL Part)": (16, -2),
        "New York NY-NJ-CT-PA (NY Part)": (-75, -34),
        "New York NY-NJ-CT-PA (NJ Part)": (-95, 24),
        "Boston MA-RI-NH-CT (MA Part)": (26, -24),
        "Minneapolis-St. Paul MN-WI (MN Part)": (-120, -14),
        "Columbus OH": (-8, 22),
        "Dallas-Fort Worth TX-OK (TX Part)": (-48, 20),
        "Houston TX": (14, 12),
        "Atlanta GA": (10, 8),
        "Los Angeles CA": (14, -12),
        "San Francisco CA": (-95, -18),
        "Detroit MI": (14, 2),
        "Cleveland OH": (14, -12),
        "Seattle WA": (-72, -16),
        "Philadelphia PA-NJ-DE-MD (PA Part)": (10, 14),
        "Corpus Christi TX": (-20, 16),
        "Lake Charles-Jennings LA": (-40, -22),
        "Baltimore MD": (-10, 18),
        "Salt Lake City UT": (-110, 2),
        "Tulsa OK": (-45, -16),
    }
    for _, r in labels.iterrows():
        dx, dy = offsets.get(r["faf_name"], (6, 4))
        name = (
            r["faf_name"]
            .replace(" TX-OK (TX Part)", "")
            .replace(" IL-IN-WI (IL Part)", " (IL)")
            .replace(" MA-RI-NH-CT (MA Part)", " (MA)")
            .replace(" MN-WI (MN Part)", "")
            .replace(" NY-NJ-CT-PA", "")
            .replace(" PA-NJ-DE-MD (PA Part)", " (PA)")
        )
        ax.annotate(
            ("★ " if r["is_shortlist"] else "") + name,
            (r["emp_log_pct"], r["tons_log_pct"]),
            fontsize=7.5,
            fontweight="bold" if r["is_shortlist"] else "normal",
            xytext=(dx, dy),
            textcoords="offset points",
            arrowprops={"arrowstyle": "-", "color": "#94A3B8", "lw": 0.6} if abs(dx) > 15 or abs(dy) > 12 else None,
        )

    handles = [
        Line2D([0], [0], marker="o", color="w", label="Beats U.S. benchmark (Top-15 markets closest to freight)", markerfacecolor=GREEN, markeredgecolor="black", markersize=9),
        Line2D([0], [0], marker="o", color="w", label="Hiring ran furthest ahead of freight (Top 15)", markerfacecolor=RED, markeredgecolor="black", markersize=9),
        Line2D([0], [0], marker="o", color="w", label="Small markets where freight outran hiring (non-Top-15)", markerfacecolor=BLUE, markeredgecolor="black", markersize=7),
        Line2D([0], [0], marker="o", color="w", label="Other U.S. markets", markerfacecolor=GRAY, markeredgecolor="black", markersize=6),
        Line2D([0], [0], color="black", linestyle="--", label="1:1 Parity (freight growth = job growth)"),
    ]
    ax.legend(handles=handles, loc="upper right", fontsize=8, frameon=True)
    ax.set_title(
        "Freight Was Flat, Hiring Boomed: Nearly Every Market Hired Faster Than Freight Grew, 2018–2024\n"
        "(Bubble size = 2024 warehousable tons across truck, rail & intermodal; dotted lines = 0% growth)",
        fontsize=11, fontweight="bold",
    )
    ax.set_xlabel("Trucking & warehousing job growth (log %, 2018–2024)")
    ax.set_ylabel("Warehousable inbound freight growth (log %, 2018–2024)")
    plt.tight_layout()
    out = BASE_DIR / "02_hiring_vs_freight.png"
    plt.savefig(out, dpi=150)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
