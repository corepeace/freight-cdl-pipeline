"""appendix_freight_per_payroll.py — Internal reference: warehousable tons per payroll dollar."""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from analytics_core import BLUE, compute_metro_panel, load_warehouse_tables  # noqa: E402


def main():
    tables = load_warehouse_tables()
    metros, _, _, _ = compute_metro_panel(tables, 2018, 2024, min_coverage_pct=80.0)
    metros["tons_per_wage_dollar"] = (metros["tons_k_end"] * 1000.0) / (metros["avg_pay_end"] * metros["emp_end"])
    top10 = metros.dropna(subset=["tons_per_wage_dollar"]).nlargest(10, "tons_per_wage_dollar").sort_values("tons_per_wage_dollar")

    print("=== APPENDIX: WAREHOUSABLE TONS PER PAYROLL DOLLAR (TOP 10 METROS, 2024) ===")
    print(top10[["faf_name", "tons_per_wage_dollar"]].round(4).to_string(index=False))

    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.barh(top10["faf_name"], top10["tons_per_wage_dollar"], color=BLUE, edgecolor="black")
    ax.bar_label(bars, fmt="%.4f", padding=4, fontsize=9)
    ax.set_title("Appendix: Freight Handled per Payroll Dollar (2024, Warehousable Cargo)", fontweight="bold")
    ax.set_xlabel("Warehousable inbound tons per logistics wage dollar ($)")
    ax.margins(x=0.15)
    plt.tight_layout()
    out = BASE_DIR / "appendix_freight_per_payroll.png"
    plt.savefig(out, dpi=150)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
