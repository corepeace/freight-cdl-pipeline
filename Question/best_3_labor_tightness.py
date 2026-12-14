"""
Freight–Labor Analytics — Q3: Where is logistics labor tight?

Two signals, both compared with the U.S. as a whole:
  x: change in inbound truck tons per trucking + warehousing job
     (more load per worker)
  y: real (CPI-adjusted) growth in average annual pay
Top-right quadrant = tight labor market.

Data flow (production architecture: live cloud MySQL queries, no static CSV exports):
  1. Connect to Aiven MySQL with SQLAlchemy engine (TLS encrypted).
  2. Query fact_faf, fact_qcew, xwalk_region_county, and dim_faf_region
     directly into Pandas via pd.read_sql().
  3. Calculate real wage growth and load per worker in pandas, then plot in matplotlib.
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from sqlalchemy import text

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from db_conn import get_engine

YEARS = list(range(2018, 2024))
CPI_2018, CPI_2023 = 251.107, 304.702  # BLS CPI-U annual averages

# ---------------------------------------------------------------------------
# 1. LOAD FROM MYSQL (SQLAlchemy + pd.read_sql) & BUILD ANSWER TABLE
# ---------------------------------------------------------------------------
# Connect live to Aiven Cloud MySQL with TLS encryption
engine = get_engine()
with engine.connect() as conn:
    # 1A. Freight tonnage by destination zone (audited non-preliminary data):
    faf = pd.read_sql(
        text("SELECT dms_dest, year, tons_thousand, is_preliminary FROM fact_faf WHERE is_preliminary = 0"),
        conn,
    )
    # 1B. County-level employment and total annual payroll for private trucking (484) & warehousing (493):
    qcew = pd.read_sql(
        text("SELECT area_fips, own_code, industry_code, year, annual_avg_emplvl, total_annual_wages FROM fact_qcew WHERE own_code = 5 AND industry_code IN ('484', '493')"),
        conn,
    )
    # 1C. Geographic crosswalk bridge table:
    crosswalk = pd.read_sql(
        text("SELECT area_fips, faf_region_id FROM xwalk_region_county"),
        conn,
    )
    # 1D. Metropolitan region descriptive metadata:
    regions = pd.read_sql(
        text("SELECT faf_region_id, faf_region_name_short, faf_region_name FROM dim_faf_region"),
        conn,
    )
engine.dispose()

# --- FREIGHT AGGREGATION ---
# Standardize destination IDs to 3-digit zero-padded strings
faf["faf_zone"] = faf["dms_dest"].str.zfill(3)
freight = (
    faf[faf["year"].between(YEARS[0], YEARS[-1])]
    .groupby(["faf_zone", "year"], as_index=False)["tons_thousand"]
    .sum()
    .rename(columns={"tons_thousand": "tons_k"})
)

# --- LABOR & WAGE AGGREGATION (BALANCED PANEL WITH CPI PREPARATION) ---
qcew["area_fips"] = qcew["area_fips"].str.zfill(5)
qcew["industry_code"] = pd.to_numeric(
    qcew["industry_code"]).astype(int).astype(str)
qcew = qcew[qcew["own_code"].eq(5)
            & qcew["industry_code"].isin(["484", "493"])
            & ~qcew["area_fips"].str.endswith("999")
            & ~qcew["area_fips"].str[:2].isin(["72", "78"])]


def county_series(value_col):
    """Pivots county data into a multi-year panel and applies bounded linear interpolation."""
    wide = qcew.pivot_table(
        index=["area_fips", "industry_code"],
        columns="year",
        values=value_col,
        aggfunc="first",
    ).reindex(columns=YEARS)
    return wide.interpolate(axis=1, limit=2, limit_area="inside"), wide


# Impute missing internal years for both employment and payroll
emp_wide_filled, emp_wide = county_series("annual_avg_emplvl")
wage_wide_filled, _ = county_series("total_annual_wages")

# Enforce balanced panel criteria on employment (endpoints present, max 2 missing internal years)
balanced = (emp_wide[YEARS[0]].notna() & emp_wide[YEARS[-1]].notna()
            & (emp_wide.isna().sum(axis=1) <= 2))

# Combine balanced employment and payroll into a unified county DataFrame
county = pd.concat(
    [
        emp_wide_filled.loc[balanced].stack().rename("emp_total"),
        wage_wide_filled.reindex(emp_wide_filled.index)
        .loc[balanced]
        .stack()
        .rename("total_wages"),
    ],
    axis=1).reset_index()

# Map county labor up to federal FAF freight zones
crosswalk["area_fips"] = crosswalk["area_fips"].str.zfill(5)
crosswalk["faf_zone"] = crosswalk["faf_region_id"].str.zfill(3)
county = county.merge(crosswalk[["area_fips", "faf_zone"]], on="area_fips",
                      how="left", validate="many_to_one")
labor = county.groupby(["faf_zone", "year"], as_index=False)[
    ["emp_total", "total_wages"]].sum()

# Merge regional freight tonnage with regional labor & payroll
panel = freight.merge(labor, on=["faf_zone", "year"], how="left")

# Compute baseline ratios:
# 1. Average nominal annual wage per logistics worker
# 2. Workload intensity: Tons of inbound truck freight per logistics worker
panel["avg_annual_pay"] = panel["total_wages"] / panel["emp_total"]
panel["tons_per_worker"] = panel["tons_k"] * 1000 / panel["emp_total"]

# --- REGIONAL GROWTH METRICS & INFLATION DEFLATION ---
regions["faf_zone"] = regions["faf_region_id"].str.zfill(3)
regions["is_metro"] = regions["faf_region_name"].str.contains(
    "CFS Area", case=False, na=False)
start = panel[panel["year"] == 2018].set_index("faf_zone")
end = panel[panel["year"] == 2023].set_index("faf_zone")

gap = pd.DataFrame(index=end.index)
gap["faf_name"] = gap.index.map(regions.set_index("faf_zone")[
                                "faf_region_name_short"])
gap["faf_label"] = gap["faf_name"]
gap["tons_k_2023"] = end["tons_k"]
gap["gap_index"] = ((end["tons_k"] / start["tons_k"] - 1) * 100
                    - (end["emp_total"] / start["emp_total"] - 1) * 100)
gap["avg_pay_2018"] = start["avg_annual_pay"]
gap["avg_pay_2023"] = end["avg_annual_pay"]
gap["tons_per_worker_2018"] = start["tons_per_worker"]
gap["tons_per_worker_2023"] = end["tons_per_worker"]
gap["tons_per_worker_change_pct"] = (
    end["tons_per_worker"] / start["tons_per_worker"] - 1) * 100
gap["is_metro"] = (regions.set_index("faf_zone")["is_metro"]
                   .reindex(gap.index).fillna(False).astype(bool))
gap["tons_2023_rank_metro"] = gap.loc[gap["is_metro"], "tons_k_2023"].rank(
    ascending=False, method="first")
gap["is_top15"] = gap["tons_2023_rank_metro"] <= 15
gap = gap.reset_index()

# --- NATIONAL BENCHMARK CALCULATIONS (CPI DEFLATION) ---
# Sum national totals to calculate nationwide average workload and real wage trends
us = panel.groupby("year")[["tons_k", "emp_total", "total_wages"]].sum()
us_tpw_chg = ((us.loc[2023, "tons_k"] / us.loc[2023, "emp_total"])
              / (us.loc[2018, "tons_k"] / us.loc[2018, "emp_total"]) - 1) * 100

# Deflate nominal national wages by the BLS Consumer Price Index (CPI-U: 251.107 -> 304.702)
us_pay_real = (
    (us.loc[2023, "total_wages"] / us.loc[2023, "emp_total"])
    / (
        us.loc[2018, "total_wages"]
        / us.loc[2018, "emp_total"]
        * CPI_2023
        / CPI_2018
    )
    - 1
) * 100

# Isolate top 15 freight metros
top15 = gap[gap["is_top15"]].sort_values("gap_index", ascending=False).copy()
top15["shortlist"] = [True] * 5 + [False] * 10

# Deflate regional nominal wages to calculate real purchasing-power pay growth
top15["real_pay_growth_pct"] = (
    top15["avg_pay_2023"]
    / (top15["avg_pay_2018"] * CPI_2023 / CPI_2018)
    - 1
) * 100

# STRUCTURAL TIGHTNESS RULE:
# A market is defined as "Tight" if:
# 1. Physical freight load per worker grew faster than the U.S. average (x-axis strain)
# 2. Employers were forced to increase real wages faster than the U.S. average (y-axis bidding)
top15["tight"] = ((top15["tons_per_worker_change_pct"] > us_tpw_chg)
                  & (top15["real_pay_growth_pct"] > us_pay_real))

print("=== TABLE: LABOR-TIGHTNESS SIGNALS, TOP 15 ===")
print(
    top15[
        [
            "faf_name",
            "shortlist",
            "tons_per_worker_2018",
            "tons_per_worker_2023",
            "tons_per_worker_change_pct",
            "real_pay_growth_pct",
            "tight",
        ]
    ].round(1).to_string(index=False)
)
print(
    f"\nU.S. benchmark: tons per job {us_tpw_chg:.1f}%, "
    f"real pay {us_pay_real:.1f}%"
)

# ---------------------------------------------------------------------------
# 2. THE ANSWER CHART (pandas .plot)
# ---------------------------------------------------------------------------
# Use green for structurally tight shortlist markets and slate blue for loose
# markets, keeping crimson/red reserved strictly for "Avoid" risk charts.
colors = top15.apply(
    lambda r: "#1B7837" if r["shortlist"] else ("#D97706" if r["tight"] else "#475569"),
    axis=1,
)
ax = top15.plot.scatter(
    x="tons_per_worker_change_pct",
    y="real_pay_growth_pct",
    c=colors,
    s=top15["shortlist"].map({True: 160, False: 70}),
    edgecolor="black",
    figsize=(10.5, 6.5),
)
ax.axvline(us_tpw_chg, color="gray", linestyle="--")
ax.axhline(us_pay_real, color="gray", linestyle="--")
ax.set_xlim(top15["tons_per_worker_change_pct"].min() - 4, 14)
ax.set_ylim(-12.2, top15["real_pay_growth_pct"].max() + 1.2)
for _, row in top15.iterrows():
    dx, dy = (-150, 5) if row["faf_label"].startswith("Dallas") else (5, 3)
    ax.annotate(
        row["faf_label"] + (" ★" if row["shortlist"] else ""),
        (row["tons_per_worker_change_pct"], row["real_pay_growth_pct"]),
        fontsize=8,
        fontweight="bold" if row["shortlist"] else "normal",
        xytext=(dx, dy),
        textcoords="offset points",
    )
ax.text(
    0.98,
    0.97,
    "TIGHT LABOR\n"
    "load per worker and real pay\n"
    "both beat the U.S.",
    transform=ax.transAxes,
    ha="right",
    va="top",
    color="#1B7837",
    fontweight="bold",
    fontsize=9,
)
ax.text(
    0.02,
    0.02,
    "LOOSE LABOR (oversupplied)",
    transform=ax.transAxes,
    color="#475569",
    fontsize=9)
ax.set_title(
    "Where Logistics Labor Is Tight, 2018–2023 "
    "(dashed lines = U.S.; green ★ = Top-5 shortlist)"
)
ax.set_xlabel("Change in inbound truck tons per logistics job (%)")
ax.set_ylabel("Real average pay growth (%)")
plt.tight_layout()
plt.savefig(BASE_DIR / "best_3_labor_tightness.png", dpi=150)
plt.show()
