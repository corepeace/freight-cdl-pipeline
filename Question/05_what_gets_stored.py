"""05_what_gets_stored.py — What each market's warehouses actually store (2024)."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from analytics_core import compute_metro_panel, load_warehouse_tables  # noqa: E402


def main():
    tables = load_warehouse_tables()
    _, top15, _, _ = compute_metro_panel(tables, 2018, 2024, top_n=15, shortlist_k=5)

    faf_base = tables["faf"]
    inbound_mask = (
        ((faf_base["flow_type"] == "domestic") & (faf_base["is_interzone"] == 1))
        | (faf_base["flow_type"] == "import")
    )
    faf24 = (
        faf_base[
            (faf_base["year"] == 2024)
            & inbound_mask
            & (faf_base["dms_mode"].isin(["1", "2", "5"]))
        ]
        .merge(tables["sctg"], on="sctg2")
        .merge(top15[["faf_zone", "faf_name", "is_shortlist", "gap_log_pts", "cold_wh_emp"]], on="faf_zone")
    )
    faf24 = faf24[faf24["storage_class"] != "Bulk (non-warehouse)"].copy()

    classes = [
        "Cold-chain (perishable)",
        "Food & beverage (mixed/dry)",
        "Secure / high-value",
        "General dry",
    ]
    order = top15.sort_values("gap_log_pts", ascending=False)["faf_name"].tolist()
    shortlist = set(top15.loc[top15["is_shortlist"], "faf_name"])

    mix = (
        faf24.pivot_table(index="faf_name", columns="storage_class", values="tons_thousand", aggfunc="sum", fill_value=0.0)
        .reindex(index=order, columns=classes, fill_value=0.0)
    )
    mix = mix.div(mix.sum(axis=1), axis=0) * 100.0

    print("=== 05. WHAT EACH MARKET'S WAREHOUSES ACTUALLY STORE (% OF WAREHOUSABLE TONS, 2024) ===")
    print(mix.round(1).to_string())

    mix.index = [f"★ {n}" if n in shortlist else n for n in mix.index]
    ax = mix.plot.barh(
        stacked=True,
        figsize=(11.5, 6.5),
        edgecolor="white",
        color=["#2563EB", "#60A5FA", "#C0392B", "#E8B04C"],
    )
    ax.invert_yaxis()
    bench = mix["Cold-chain (perishable)"].mean()
    ax.axvline(bench, color="navy", linestyle="--", linewidth=1, label=f"Avg. perishable cold-chain ({bench:.1f}%)")
    for i, v in enumerate(mix["Cold-chain (perishable)"]):
        if v >= 4:
            ax.text(v / 2, i, f"{v:.0f}%", ha="center", va="center", fontsize=7.5, color="white")
    ax.set_title(
        "What Each Market's Warehouses Actually Store: Dry, Refrigerated, or High-Value (2024)\n"
        "(★ = Top 5 shortlist; live animals, gravel, coal & fuel removed; SCTG 07 mixed food separated)",
        fontsize=11, fontweight="bold",
    )
    ax.set_xlabel("Share of warehousable inbound freight tons (%)")
    ax.set_xlim(0, 100)
    ax.legend(bbox_to_anchor=(1.01, 1), loc="upper left", title="Storage profile")
    plt.tight_layout()
    out = BASE_DIR / "05_what_gets_stored.png"
    plt.savefig(out, dpi=150)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
