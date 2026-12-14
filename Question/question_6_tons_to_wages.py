"""
Freight–Labor Analytics — Q6: Freight Load vs. Payroll Leverage (Tons to Wages Ratio)

Connects live to Aiven MySQL, pulls inbound truck tons from fact_faf and 
wages from fact_qcew, calculates the ratio of tons per wage dollar, and 
plots the Top 10 regions with a horizontal bar chart.

Data Flow (Production Architecture: Live cloud MySQL queries, no static CSV files):
  1. Connect to Aiven MySQL with SQLAlchemy engine (TLS encrypted).
  2. Query fact_faf, fact_qcew, xwalk_region_county, and dim_faf_region
     directly into Pandas via pd.read_sql().
  3. Clean text noise and perform type casting via pd.to_numeric().
  4. Identify top 10 regions by tons per wage dollar and save question_6_tons_to_wages.png.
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

CHART_PATH = BASE_DIR / "question_6_tons_to_wages.png"
REGION = "Region"
RATIO = "Ratio of Tons to Wages"

# ---------------------------------------------------------------------------
# 1. QUERY LIVE DATABASE (SQLAlchemy + pd.read_sql)
# ---------------------------------------------------------------------------
# Connect live to Aiven MySQL with encrypted TLS
engine = get_engine()
with engine.connect() as conn:
    # 1A. Inbound truck freight (2023) by destination region:
    # Pushes the aggregation to MySQL: SUM(tons_thousand * 1000) converts thousands of tons to exact tons
    faf = pd.read_sql(
        text("SELECT dms_dest AS faf_region_id, SUM(tons_thousand * 1000) AS total_tons "
             "FROM fact_faf WHERE year = 2023 AND is_preliminary = 0 "
             "GROUP BY dms_dest"),
        conn,
    )
    # 1B. Total annual wages (2023) mapped to FAF regions for trucking (484) & warehousing (493):
    # Joins county payroll from fact_qcew with xwalk_region_county directly inside SQL
    wages = pd.read_sql(
        text("SELECT x.faf_region_id, SUM(q.total_annual_wages) AS total_wages "
             "FROM fact_qcew q "
             "JOIN xwalk_region_county x ON q.area_fips = x.area_fips "
             "WHERE q.year = 2023 AND q.own_code = 5 AND q.industry_code IN ('484', '493') "
             "GROUP BY x.faf_region_id"),
        conn,
    )
    # 1C. Region descriptive names from dim_faf_region
    regions = pd.read_sql(
        text("SELECT faf_region_id, faf_region_name_short AS Region FROM dim_faf_region"),
        conn,
    )
engine.dispose()

# Standardize geographic keys with 3-digit zero-padding
faf["faf_region_id"] = faf["faf_region_id"].astype(str).str.zfill(3)
wages["faf_region_id"] = wages["faf_region_id"].astype(str).str.zfill(3)
regions["faf_region_id"] = regions["faf_region_id"].astype(str).str.zfill(3)

# ---------------------------------------------------------------------------
# 2. MERGE DATA AND COMPUTE FREIGHT-TO-PAYROLL LEVERAGE RATIO
# ---------------------------------------------------------------------------
# Combine region descriptions, total freight tonnage, and total annual payroll
summary = regions.merge(faf, on="faf_region_id").merge(wages, on="faf_region_id")

# ECONOMIC METRIC: Freight Tons per Wage Dollar
# Measures physical cargo burden handled for each dollar invested in logistics payroll
summary[RATIO] = summary["total_tons"] / summary["total_wages"]

# ---------------------------------------------------------------------------
# 3. DATA NORMALIZATION & VALIDATION: TYPE CASTING, TEXT STRIPPING & DROPNA
# ---------------------------------------------------------------------------
# Programmatic noise removal: strip any non-numeric characters using regex,
# then enforce float conversion via pd.to_numeric()
summary[RATIO] = pd.to_numeric(
    summary[RATIO].astype(str).str.replace(r"[^0-9.\-]", "", regex=True),
    errors="coerce",
)

# Missing value diagnosis & remediation: drop any NaN values and select the Top 10 highest-leverage hubs
top10 = summary.dropna(subset=[RATIO]).nlargest(10, RATIO)

print("\n=== TOP 10 REGIONS: RATIO OF TONS TO WAGES (2023) ===")
print(top10[[REGION, RATIO]].to_string(index=False))

# ---------------------------------------------------------------------------
# 4. PLOT AND SAVE THE CHART
# ---------------------------------------------------------------------------
# Sort so the biggest bar ends up at the top of the horizontal chart
plot_df = top10.sort_values(RATIO)

fig, ax = plt.subplots(figsize=(10, 6.5), dpi=300)
bars = ax.barh(plot_df[REGION], plot_df[RATIO], color="#2563EB", edgecolor="#1D4ED8", height=0.65)
ax.bar_label(bars, fmt="%.4f", padding=5, fontsize=10, fontweight="bold", color="#1E293B")

ax.set_title("Top 10 Freight Regions: Ratio of Tons to Wages (2023)", fontsize=14, fontweight="bold", pad=15)
ax.set_xlabel("Tons of Inbound Freight per Wage Dollar ($)", fontsize=11, fontweight="medium", labelpad=8)
ax.margins(x=0.15)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.grid(axis="x", linestyle="--", alpha=0.5)

plt.tight_layout()
plt.savefig(CHART_PATH, dpi=300, bbox_inches="tight")
print(f"\nChart successfully generated and saved to: {CHART_PATH}")
