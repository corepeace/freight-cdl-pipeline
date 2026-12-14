"""
Freight–Labor Analytics — Main Question
Which 5 of the top 15 FAF metros (by 2023 inbound truck tons) have the largest
Freight–Labor Gap Index?
Gap = % growth in truck tons − % growth in 484+493 jobs

Answer chart: one ranked horizontal bar of the Gap Index, top 5 highlighted
in green, with the national gap drawn as a benchmark line.

Data flow (production architecture: live cloud MySQL queries, no static CSV exports):
  1. Connect to Aiven MySQL with SQLAlchemy engine (TLS encrypted).
  2. Query fact_faf, fact_qcew, xwalk_region_county, and dim_faf_region
     directly into Pandas via pd.read_sql().
  3. Calculate Gap Index in pandas and plot with matplotlib.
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

# ---------------------------------------------------------------------------
# 1. LOAD FROM MYSQL (SQLAlchemy + pd.read_sql) & BUILD ANSWER TABLE
# ---------------------------------------------------------------------------
# Connect live to Aiven Cloud MySQL using our centralized connector (TLS encrypted)
engine = get_engine()
with engine.connect() as conn:
    # 1A. Inbound truck freight (fact_faf):
    # Only final audited federal statistics are loaded (is_preliminary = 0)
    faf = pd.read_sql(
        text("SELECT dms_dest, year, tons_thousand, is_preliminary FROM fact_faf WHERE is_preliminary = 0"),
        conn,
    )
    # 1B. County-level logistics employment (fact_qcew):
    # own_code = 5 restricts to private commercial employers (excluding govt/military)
    # industry_code IN ('484', '493') targets Truck Transportation + Warehousing & Storage
    qcew = pd.read_sql(
        text("SELECT area_fips, own_code, industry_code, year, annual_avg_emplvl FROM fact_qcew WHERE own_code = 5 AND industry_code IN ('484', '493')"),
        conn,
    )
    # 1C. Spatial bridge table (xwalk_region_county):
    # Maps 3,142+ county FIPS codes to their parent federal FAF freight zones
    crosswalk = pd.read_sql(
        text("SELECT area_fips, faf_region_id FROM xwalk_region_county"),
        conn,
    )
    # 1D. Geographic dimension lookup (dim_faf_region):
    # Supplies official metropolitan area titles and short descriptive labels
    regions = pd.read_sql(
        text("SELECT faf_region_id, faf_region_name_short, faf_region_name FROM dim_faf_region"),
        conn,
    )
engine.dispose()

# ---------------------------------------------------------------------------
# 2. DATA WRANGLING & CLEANING: FREIGHT DATA
# ---------------------------------------------------------------------------
# Standardize destination zone codes to 3-digit zero-padded strings (e.g. '061')
# to ensure reliable joins with the region dimension table.
faf["faf_zone"] = faf["dms_dest"].str.zfill(3)

# Data hygiene check: guarantee no preliminary placeholder data entered the calculation
if faf["is_preliminary"].astype(str).str.lower().eq("true").any():
    raise ValueError("The freight input contains preliminary data.")

# Filter to the study window (2018-2023) and sum inbound truck tonnage by zone and year
freight = (faf[faf["year"].between(YEARS[0], YEARS[-1])]
           .groupby(["faf_zone", "year"], as_index=False)["tons_thousand"]
           .sum()
           .rename(columns={"tons_thousand": "tons_k"}))

# ---------------------------------------------------------------------------
# 3. DATA WRANGLING & CLEANING: LABOR DATA (BALANCED PANEL & INTERPOLATION)
# ---------------------------------------------------------------------------
# Standardize county FIPS codes to 5-digit strings with leading zeros (e.g. '06037')
qcew["area_fips"] = qcew["area_fips"].str.zfill(5)

# Cast industry_code to integer and back to string to eliminate any trailing decimals
qcew["industry_code"] = pd.to_numeric(
    qcew["industry_code"],
    errors="raise").astype(int).astype(str)

# Apply data hygiene filters:
# - own_code == 5: private commercial establishments only
# - industry_code in ('484', '493'): trucking and warehousing only
# - exclude '999' suffix: statewide unclassified county aggregates
# - exclude '72' and '78' prefixes: Puerto Rico and U.S. Virgin Islands (out of scope)
qcew = qcew[
    qcew["own_code"].eq(5)
    & qcew["industry_code"].isin(["484", "493"])
    & ~qcew["area_fips"].str.endswith("999")
    & ~qcew["area_fips"].str[:2].isin(["72", "78"])
]

# Reshape into a county x industry time-series panel across all years (2018-2023)
employment = qcew.pivot_table(
    index=["area_fips", "industry_code"],
    columns="year",
    values="annual_avg_emplvl",
    aggfunc="first",
).reindex(columns=YEARS)

# Balanced Panel Criteria:
# 1. County must have valid reported employment at both endpoints (2018 and 2023).
# 2. County cannot have more than 2 missing intermediate years (avoids artificial volatility).
missing_years = employment.isna().sum(axis=1)
balanced = (
    employment[YEARS[0]].notna()
    & employment[YEARS[-1]].notna()
    & (missing_years <= 2)
)

# Bounded Linear Interpolation:
# Impute internal missing years (max 2 consecutive gaps) strictly inside observed endpoints.
# This recovers transient BLS confidentiality suppressions without extrapolating trends.
employment = employment.interpolate(axis=1, limit=2, limit_area="inside")

# Keep only validated balanced-panel counties and stack back into a clean long format
employment = employment.loc[balanced].stack().rename("emp_total").reset_index()

# ---------------------------------------------------------------------------
# 4. SPATIAL RESOLUTION: MAP COUNTIES UPWARD TO FAF FREIGHT REGIONS
# ---------------------------------------------------------------------------
# Zero-pad crosswalk keys to guarantee string alignment
crosswalk["area_fips"] = crosswalk["area_fips"].str.zfill(5)
crosswalk["faf_zone"] = crosswalk["faf_region_id"].str.zfill(3)

# Merge county employment with the geographic bridge table.
# validate="many_to_one" ensures multiple counties map into single FAF regions without row multiplication.
employment = employment.merge(
    crosswalk[["area_fips", "faf_zone"]],
    on="area_fips",
    how="left",
    validate="many_to_one",
)

# Integrity verification: assert zero orphan counties exist in the matched labor extract
if employment["faf_zone"].isna().any():
    raise ValueError("Some QCEW counties have no FAF region in the crosswalk.")

# Aggregate total logistics labor (trucking + warehousing) by FAF zone and year
labor = (employment.groupby(["faf_zone", "year"], as_index=False)["emp_total"]
         .sum())

# ---------------------------------------------------------------------------
# 5. MERGE FREIGHT & LABOR, COMPUTE GAP INDEX & SELECT TOP 5 SHORTLIST
# ---------------------------------------------------------------------------
# Standardize region lookups
regions["faf_zone"] = regions["faf_region_id"].str.zfill(3)
region_names = regions.set_index("faf_zone")["faf_region_name_short"]

# Identify metropolitan areas: CFS Area designations that are not rural "Remainder of State"
regions["is_metro"] = regions["faf_region_name"].str.contains(
    "CFS Area", case=False, na=False
)
metro_by_zone = regions.set_index("faf_zone")["is_metro"]

# Join regional freight tonnage with regional logistics employment
region_year = freight.merge(labor, on=["faf_zone", "year"], how="left")

# Compute national benchmark: 2018 -> 2023 nationwide freight vs. labor growth
national = region_year.groupby("year")[["tons_k", "emp_total"]].sum()
growth = (national.loc[2023] / national.loc[2018] - 1) * 100
national_gap = growth["tons_k"] - growth["emp_total"]

# Isolate 2018 (start) and 2023 (end) endpoints to compute 5-year growth rates
start = region_year[region_year["year"] == 2018].set_index("faf_zone")
end = region_year[region_year["year"] == 2023].set_index("faf_zone")

# Build the regional Gap Index dataframe:
# Gap Index = (% Growth in Inbound Truck Tons) - (% Growth in Logistics Jobs)
gap = pd.DataFrame(index=end.index)
gap["faf_name"] = gap.index.map(region_names)
gap["tons_k_2023"] = end["tons_k"]
gap["tons_growth_pct"] = (end["tons_k"] / start["tons_k"] - 1) * 100
gap["emp_growth_pct"] = (end["emp_total"] / start["emp_total"] - 1) * 100
gap["gap_index"] = gap["tons_growth_pct"] - gap["emp_growth_pct"]
gap["is_metro"] = metro_by_zone.reindex(gap.index).fillna(False)

# Filter for the 15 largest U.S. metropolitan freight markets by 2023 inbound tonnage,
# then rank them by Freight-Labor Gap Index to isolate the top opportunity markets.
metro_gap = gap[gap["is_metro"]].sort_values("tons_k_2023", ascending=False)
total_metro_tons = metro_gap["tons_k_2023"].sum()

top15 = metro_gap.head(15).sort_values("gap_index", ascending=False)
top15 = top15.set_index("faf_name")

# Create a boolean flag for the Top 5 shortlisted markets
top15["shortlist"] = range(1, len(top15) + 1)
top15["shortlist"] = top15["shortlist"] <= 5

print("=== TABLE: TOP 15 METROS RANKED BY FREIGHT–LABOR GAP INDEX ===")
print(
    top15[
        [
            "tons_k_2023",
            "tons_growth_pct",
            "emp_growth_pct",
            "gap_index",
            "shortlist",
        ]
    ].round(1).to_string()
)
print(f"\nNational gap: {national_gap:.1f} points")

# Cutoff sensitivity check (Top 10 vs. Top 15 vs. Top 20) to justify the N=15 boundary
print("\n=== SENSITIVITY CHECK: METRO TONNAGE CUTOFF (TOP 10 vs. TOP 15 vs. TOP 20) ===")
for n in (10, 15, 20):
    subset = metro_gap.head(n)
    share_pct = subset["tons_k_2023"].sum() / total_metro_tons * 100
    min_tons_m = subset["tons_k_2023"].min() / 1000
    leaders = subset.sort_values("gap_index", ascending=False).head(5)
    leader_str = ", ".join(
        f"{r['faf_name']} ({r['gap_index']:+.1f})"
        for _, r in leaders.iterrows()
    )
    print(
        f"Top {n:2d}: {share_pct:4.1f}% of U.S. metro truck tons "
        f"(min {min_tons_m:5.1f}M tons) | Top 5 by Gap: {leader_str}"
    )

# ---------------------------------------------------------------------------
# 6. STRATEGIC VISUALIZATION: RANKED HORIZONTAL BAR PLOT
# ---------------------------------------------------------------------------
# Highlight the Top 5 shortlist in green ('#1B7837') and other metros in gray ('#D1D5DB')
colors = top15["shortlist"].map({True: "#1B7837", False: "#D1D5DB"})

# Plot horizontal bars
ax = top15["gap_index"].plot.barh(
    figsize=(10, 6), color=colors, edgecolor="black")

# Rank 1 at the top of the chart for intuitive executive reading
ax.invert_yaxis()

# Draw reference lines: zero line and the U.S. national benchmark (-29.8 points)
ax.axvline(0, color="black", linewidth=1)
ax.axvline(national_gap, color="red", linestyle="--",
           label=f"U.S. gap ({national_gap:.1f} pts)")

# Add exact numeric data labels to each bar
for i, value in enumerate(top15["gap_index"]):
    ax.text(value - 1, i, f"{value:.1f}", va="center", ha="right", fontsize=8)

# Format chart title, labels, limits, and legend
ax.set_title(
    "Top 5 Metros to Prioritize: Largest Freight–Labor Gap, 2018–2023\n"
    "(green = shortlist; all 15 are negative because jobs grew faster "
    "than freight)"
)
ax.set_xlabel("Freight–Labor Gap Index (truck-ton growth % − job growth %)")
ax.set_ylabel("")
ax.set_xlim(top15["gap_index"].min() - 12, 2)
ax.legend(handles=[ax.lines[-1]], loc="upper left")
plt.tight_layout()

# Save publication-quality figure to disk
chart_path = BASE_DIR / "best_0_main_top5_shortlist.png"
plt.savefig(chart_path, dpi=150)
print(f"Chart saved to {chart_path}")
plt.show()
