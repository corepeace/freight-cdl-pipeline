"""04_hardest_to_hire.py — Where warehouse workers are hardest to find."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from analytics_core import AMBER, GREEN, SLATE, compute_metro_panel, load_warehouse_tables  # noqa: E402


def main():
    tables = load_warehouse_tables()
    _, top15, us_stats, _ = compute_metro_panel(tables, 2018, 2024, top_n=15, shortlist_k=5)
    us_tpw = us_stats["us_tpw_chg"]
    us_pay = us_stats["us_real_pay_chg"]

    top15["tight"] = (top15["tons_per_worker_chg_pct"] > us_tpw) & (top15["real_pay_growth_pct"] > us_pay)
    print("=== 04. WHERE WAREHOUSE WORKERS ARE HARDEST TO FIND (2018 vs 2024) ===")
    print(
        top15[
            ["faf_name", "is_shortlist", "tons_per_worker_start", "tons_per_worker_end",
             "tons_per_worker_chg_pct", "real_pay_growth_pct", "tight"]
        ].round(1).to_string(index=False)
    )
    print(f"\nU.S. average: load/worker {us_tpw:.1f}%, real pay {us_pay:.1f}%")

    colors = top15.apply(
        lambda r: GREEN if r["is_shortlist"] else (AMBER if r["tight"] else SLATE),
        axis=1,
    )
    fig, ax = plt.subplots(figsize=(10.8, 6.5))
    ax.scatter(
        top15["tons_per_worker_chg_pct"],
        top15["real_pay_growth_pct"],
        c=colors,
        s=top15["is_shortlist"].map({True: 160, False: 75}),
        edgecolor="black",
    )
    ax.axvline(us_tpw, color="gray", linestyle="--")
    ax.axhline(us_pay, color="gray", linestyle="--")
    ax.set_xlim(float(top15["tons_per_worker_chg_pct"].min()) - 4, 14)
    ax.set_ylim(float(top15["real_pay_growth_pct"].min()) - 2.0, float(top15["real_pay_growth_pct"].max()) + 1.5)

    offsets = {
        "Columbus OH": (8, 8),
        "Boston MA-RI-NH-CT (MA Part)": (-135, 18),
        "New York NY-NJ-CT-PA (NJ Part)": (10, 6),
        "Minneapolis-St. Paul MN-WI (MN Part)": (-20, -24),
        "New York NY-NJ-CT-PA (NY Part)": (10, -10),
        "Chicago IL-IN-WI (IL Part)": (8, -4),
        "Dallas-Fort Worth TX-OK (TX Part)": (8, 4),
        "Seattle WA": (8, 5),
        "Atlanta GA": (8, 5),
        "Houston TX": (8, -6),
        "Philadelphia PA-NJ-DE-MD (PA Part)": (8, -6),
        "Los Angeles CA": (8, -3),
        "San Francisco CA": (8, 3),
        "Detroit MI": (8, 3),
        "Cleveland OH": (8, 3),
    }
    for _, r in top15.iterrows():
        short_lbl = (
            r["faf_name"]
            .replace(" MN-WI (MN Part)", "")
            .replace(" MA-RI-NH-CT (MA Part)", " (MA)")
            .replace(" NY-NJ-CT-PA", "")
            .replace(" IL-IN-WI (IL Part)", " (IL)")
            .replace(" TX-OK (TX Part)", "")
            .replace(" PA-NJ-DE-MD (PA Part)", " (PA)")
        )
        lbl = short_lbl + (" ★" if r["is_shortlist"] else "")
        dx, dy = offsets.get(r["faf_name"], (6, 3))
        ax.annotate(
            lbl,
            (r["tons_per_worker_chg_pct"], r["real_pay_growth_pct"]),
            fontsize=8,
            fontweight="bold" if r["is_shortlist"] else "normal",
            xytext=(dx, dy),
            textcoords="offset points",
            arrowprops={"arrowstyle": "-", "color": "#94A3B8", "lw": 0.6} if abs(dx) > 15 or abs(dy) > 12 else None,
        )
    ax.text(
        0.98, 0.97,
        "HARDEST TO STAFF\nHeavier relative load &\nrising real pay (vs. U.S.)",
        transform=ax.transAxes, ha="right", va="top", color=GREEN, fontweight="bold", fontsize=9,
    )
    ax.text(0.02, 0.02, "EASIER TO STAFF (rising headcount, falling real pay)", transform=ax.transAxes, color=SLATE, fontsize=9)
    ax.set_title(
        "Where Warehouse Workers Are Hardest to Find: Heavier Workloads & Rising Real Pay, 2018–2024\n"
        "(Dashed lines = U.S. average; green ★ = Top-5 shortlist)",
        fontsize=11, fontweight="bold",
    )
    ax.set_xlabel("Change in warehousable tons per worker (%)")
    ax.set_ylabel("CPI-adjusted real average pay growth (%)")
    plt.tight_layout()
    out = BASE_DIR / "04_hardest_to_hire.png"
    plt.savefig(out, dpi=150)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
