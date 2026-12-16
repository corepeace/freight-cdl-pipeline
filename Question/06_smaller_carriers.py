"""06_smaller_carriers.py — More trucking companies, fewer workers each (balanced panel + FMCSA)."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from analytics_core import AMBER, load_warehouse_tables  # noqa: E402


def main():
    tables = load_warehouse_tables()
    q = tables["qcew"]
    fmcsa = tables["fmcsa"]

    # Same canonical balanced panel (is_bal_2025 = 1) so suppression never shifts county mix across years
    t484 = q[(q["industry_code"] == "484") & (q["is_bal_2025"] == 1) & (q["year"].between(2018, 2025))].copy()
    us = t484.groupby("year")[["annual_avg_estabs", "emp_bal_2025"]].sum().sort_index()
    us.columns = ["establishments", "employment"]
    us["avg_size"] = us["employment"] / us["establishments"]
    us["estabs_idx"] = us["establishments"] / us.loc[2018, "establishments"] * 100.0
    us["jobs_idx"] = us["employment"] / us.loc[2018, "employment"] * 100.0

    est_chg = us.loc[2025, "estabs_idx"] - 100.0
    job_chg = us.loc[2025, "jobs_idx"] - 100.0
    total_carriers = int(fmcsa["forhire_carriers"].sum())
    owner_ops = int(fmcsa["owner_op_carriers"].sum())

    print("=== 06. CANONICAL BALANCED TRUCKING PANEL (NAICS 484, 2018-2025) ===")
    print(us.round(1).to_string())
    print(f"\nFMCSA active for-hire carriers: {total_carriers:,} | single-truck owner-operators: {owner_ops:,} ({owner_ops/total_carriers*100:.1f}%)")

    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    ax.plot(us.index, us["estabs_idx"], marker="o", linewidth=3, color="#6D28D9", label="Employer trucking sites (NAICS 484)")
    ax.plot(us.index, us["jobs_idx"], marker="o", linewidth=3, color=AMBER, label="Trucking payroll jobs (NAICS 484)")
    ax.axhline(100, color="#64748B", linestyle="--", linewidth=1)
    ax.annotate(f"{est_chg:+.0f}%", (2025, us.loc[2025, "estabs_idx"]), xytext=(8, 0), textcoords="offset points", fontweight="bold", fontsize=12, color="#6D28D9")
    ax.annotate(f"{job_chg:+.0f}%", (2025, us.loc[2025, "jobs_idx"]), xytext=(8, 0), textcoords="offset points", fontweight="bold", fontsize=12, color=AMBER)

    ax.text(
        0.02, 0.78,
        f"Average site shrank: {us.loc[2018,'avg_size']:.1f} → {us.loc[2025,'avg_size']:.1f} workers\n"
        f"Plus {owner_ops:,} FMCSA for-hire single-truck owner-ops\n"
        f"({owner_ops/total_carriers*100:.0f}% of {total_carriers:,} active for-hire USDOT carriers)",
        transform=ax.transAxes, fontsize=9.5,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "#F8FAFC", "edgecolor": "#CBD5E1"},
    )
    ax.set_title(
        f"More Trucking Companies, Fewer Drivers Each: Establishments {est_chg:+.0f}% vs. Jobs {job_chg:+.0f}% (2018–2025)\n"
        "(Canonical balanced county panel; paired with live DOT FMCSA owner-operator counts)",
        fontsize=11, fontweight="bold",
    )
    ax.set_ylabel("Index (2018 = 100)")
    ax.set_xlim(2017.8, 2025.6)
    ax.legend(loc="upper left")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    plt.tight_layout()
    out = BASE_DIR / "06_smaller_carriers.png"
    plt.savefig(out, dpi=150)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
