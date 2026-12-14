"""
Freight–Labor Analytics — Q1: Where is freight outrunning labor?

Answer chart: one scatter of every FAF metro, job growth (x) vs.
truck-ton growth (y).
Points above the dashed 45° line are where freight grew faster than labor.

Data flow (production architecture: live cloud MySQL queries, no static CSV exports):
  1. Connect to Aiven MySQL with SQLAlchemy engine (TLS encrypted).
  2. Query fact_faf, fact_qcew, xwalk_region_county, and dim_faf_region
     directly into Pandas via pd.read_sql().
  3. Calculate growth rates in pandas and plot with matplotlib.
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
# Connect live to Aiven Cloud MySQL using centralized TLS-encrypted engine
engine = get_engine()
with engine.connect() as conn:
    # Final truck freight tons by destination zone (excluding preliminary data)
    faf = pd.read_sql(
        text("SELECT dms_dest, year, tons_thousand, is_preliminary FROM fact_faf WHERE is_preliminary = 0"),
        conn,
    )
    # County-level private commercial employment & establishment counts (NAICS 484 & 493)
    qcew = pd.read_sql(
        text("SELECT area_fips, own_code, industry_code, year, annual_avg_emplvl, annual_avg_estabs FROM fact_qcew WHERE own_code = 5 AND industry_code IN ('484', '493')"),
        conn,
    )
    # County-to-FAF spatial crosswalk
    crosswalk = pd.read_sql(
        text("SELECT area_fips, faf_region_id FROM xwalk_region_county"),
        conn,
    )
    # FAF region descriptive metadata
    regions = pd.read_sql(
        text("SELECT faf_region_id, faf_region_name_short, faf_region_name FROM dim_faf_region"),
        conn,
    )
engine.dispose()

# --- FREIGHT AGGREGATION ---
# Standardize destination IDs with 3-digit zero-padding (e.g. '040')
faf["faf_zone"] = faf["dms_dest"].str.zfill(3)
freight = (
    faf[faf["year"].between(YEARS[0], YEARS[-1])]
    .groupby(["faf_zone", "year"], as_index=False)["tons_thousand"]
    .sum()
    .rename(columns={"tons_thousand": "tons_k"})
)

# --- LABOR AGGREGATION (BALANCED PANEL & BOUNDED INTERPOLATION) ---
# Standardize FIPS to 5 digits and cast industry codes cleanly
qcew["area_fips"] = qcew["area_fips"].str.zfill(5)
qcew["industry_code"] = pd.to_numeric(
    qcew["industry_code"]).astype(int).astype(str)

# Filter for in-scope private logistics employers and exclude unclassified/territory records
qcew = qcew[qcew["own_code"].eq(5)
            & qcew["industry_code"].isin(["484", "493"])
            & ~qcew["area_fips"].str.endswith("999")
            & ~qcew["area_fips"].str[:2].isin(["72", "78"])]

# Reshape into a time-series matrix across 2018-2023
employment = qcew.pivot_table(
    index=["area_fips", "industry_code"],
    columns="year",
    values="annual_avg_emplvl",
    aggfunc="first",
).reindex(columns=YEARS)

# Balanced panel rule: valid data at both 2018 and 2023 endpoints with max 2 missing internal years
balanced = (employment[YEARS[0]].notna() & employment[YEARS[-1]].notna()
            & (employment.isna().sum(axis=1) <= 2))

# Impute internal missing years strictly bounded between observed years
employment = employment.interpolate(axis=1, limit=2, limit_area="inside")
employment = employment.loc[balanced].stack().rename("emp_total").reset_index()

# Map county employment up to federal FAF freight zones via the spatial bridge table
crosswalk["area_fips"] = crosswalk["area_fips"].str.zfill(5)
crosswalk["faf_zone"] = crosswalk["faf_region_id"].str.zfill(3)
employment = employment.merge(
    crosswalk[["area_fips", "faf_zone"]],
    on="area_fips",
    how="left",
    validate="many_to_one",
)
labor = employment.groupby(["faf_zone", "year"], as_index=False)[
    "emp_total"].sum()

# --- COVERAGE AUDIT ---
# Calculate the percentage of 2023 reported establishments preserved in our balanced panel
# to ensure our balanced filtering does not cause reporting or sample attrition bias
estabs23 = qcew[qcew["year"] == 2023].merge(
    crosswalk[["area_fips", "faf_zone"]], on="area_fips")
estabs23["kept"] = (estabs23.set_index(["area_fips", "industry_code"]).index
                    .isin(balanced[balanced].index))
coverage = (
    estabs23[estabs23["kept"]].groupby("faf_zone")["annual_avg_estabs"].sum()
    / estabs23.groupby("faf_zone")["annual_avg_estabs"].sum()
    * 100
)

# Merge freight and labor panels by zone and year
panel = freight.merge(labor, on=["faf_zone", "year"], how="left")

# --- NATIONAL BENCHMARK (SAME CUT-OFF USED IN Q0 AND Q4) ---
us = panel.groupby("year")[["tons_k", "emp_total"]].sum()
us_growth = (us.loc[2023] / us.loc[2018] - 1) * 100
us_gap = us_growth["tons_k"] - us_growth["emp_total"]

# --- COMPUTE 5-YEAR GROWTH RATES & GAP INDEX ---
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
gap["tons_growth_pct"] = (end["tons_k"] / start["tons_k"] - 1) * 100
gap["emp_growth_pct"] = (end["emp_total"] / start["emp_total"] - 1) * 100
gap["gap_index"] = gap["tons_growth_pct"] - gap["emp_growth_pct"]
gap["coverage_pct_2023"] = coverage.reindex(gap.index)
gap["is_metro"] = (regions.set_index("faf_zone")["is_metro"]
                   .reindex(gap.index).fillna(False).astype(bool))
gap["tons_2023_rank_metro"] = gap.loc[gap["is_metro"], "tons_k_2023"].rank(
    ascending=False, method="first")
gap["is_top15"] = gap["tons_2023_rank_metro"] <= 15

# Filter for metropolitan regions with robust data coverage (>= 80% coverage)
metros = gap[gap["is_metro"] & (gap["coverage_pct_2023"] >= 80)].copy()

# Flag regions where freight demand outran labor supply (Gap Index > 0)
metros["freight_outruns_labor"] = metros["gap_index"] > 0
metros["is_shortlist"] = metros["is_top15"] & (metros["gap_index"] >= us_gap)

print("=== TABLE: METROS WHERE FREIGHT GREW FASTER THAN LABOR (GAP > 0) ===")
above_parity = metros[metros["freight_outruns_labor"]].sort_values(
    "gap_index", ascending=False
).copy()
above_parity["driver"] = above_parity["tons_growth_pct"].apply(
    lambda t: "Freight grew (>0%)" if t > 0 else "Both shrank (jobs fell faster)"
)
print(
    above_parity[
        [
            "faf_name",
            "tons_2023_rank_metro",
            "tons_k_2023",
            "tons_growth_pct",
            "emp_growth_pct",
            "gap_index",
            "driver",
        ]
    ].round(1).to_string(index=False)
)
pos_freight = (above_parity["tons_growth_pct"] > 0).sum()
print(
    f"\n{len(above_parity)} of {len(metros)} metros sit above parity "
    f"({pos_freight} with positive freight growth, "
    f"{len(above_parity) - pos_freight} where both shrank); "
    f"top-15 metros above parity: "
    f"{metros.loc[metros['freight_outruns_labor'], 'is_top15'].sum()}"
)

# ---------------------------------------------------------------------------
# 2. THE ANSWER CHART (UNIFIED DECISION-TIER COLORS + 0% CROSSHAIRS)
# ---------------------------------------------------------------------------
# Consistent visual language across the project:
#   Green = Top-5 Shortlist (top-15 hubs closest to 45° parity, above U.S. gap)
#   Red   = Top-15 Oversupplied / Avoid long-term (below U.S. gap benchmark)
#   Blue  = Small/specialized hubs above 45° parity (not Top-15 scale)
#   Gray  = Other non-Top-15 metros below parity
from matplotlib.lines import Line2D

tier_colors = {
    "shortlist": "#1B7837",
    "avoid_top15": "#C0392B",
    "above_parity_small": "#2563EB",
    "other": "#D1D5DB",
}


def _assign_tier(row):
    if row["is_shortlist"]:
        return "shortlist"
    if row["is_top15"]:
        return "avoid_top15"
    if row["freight_outruns_labor"]:
        return "above_parity_small"
    return "other"


metros["tier"] = metros.apply(_assign_tier, axis=1)
metros["color"] = metros["tier"].map(tier_colors)

fig, ax = plt.subplots(figsize=(11.5, 7))

# Draw background first so highlighted tiers sit cleanly on top
for tier_key, alpha_val, z_val in [
    ("other", 0.55, 2),
    ("above_parity_small", 0.85, 3),
    ("avoid_top15", 0.85, 4),
    ("shortlist", 0.95, 5),
]:
    sub = metros[metros["tier"] == tier_key]
    ax.scatter(
        sub["emp_growth_pct"],
        sub["tons_growth_pct"],
        c=sub["color"],
        s=sub["tons_k_2023"] / 800 + 18,
        alpha=alpha_val,
        edgecolor="black",
        linewidth=0.8,
        zorder=z_val,
    )

lo, hi = -30, metros["emp_growth_pct"].max() + 8
ax.plot([lo, hi], [lo, hi], "k--", linewidth=1.1, zorder=1)
ax.fill_between([lo, hi], [lo, hi], 40, color="#2563EB", alpha=0.05, zorder=0)
ax.axhline(0, color="#64748B", linestyle=":", linewidth=0.9, zorder=1)
ax.axvline(0, color="#64748B", linestyle=":", linewidth=0.9, zorder=1)
ax.set_xlim(lo, hi)
ax.set_ylim(-15, 22)

# Clean, collision-avoiding label offsets for executive readability
CUSTOM_OFFSETS = {
    "Dallas-Fort Worth TX-OK (TX Part)": (-18, 30),
    "Houston TX": (12, 10),
    "Atlanta GA": (10, -8),
    "Miami FL": (10, 4),
    "Austin TX": (-8, 12),
    "San Antonio TX": (10, 4),
    "Detroit MI": (10, -2),
    "Los Angeles CA": (16, 10),
    "San Francisco CA": (16, -12),
    "Seattle WA": (10, -4),
    "Minneapolis-St. Paul MN-WI (MN Part)": (-48, 16),
    "Boston MA-RI-NH-CT (MA Part)": (-10, -40),
    "New York NY-NJ-CT-PA (NY Part)": (-132, -8),
    "Chicago IL-IN-WI (IL Part)": (14, -20),
    "New York NY-NJ-CT-PA (NJ Part)": (16, 12),
    "Corpus Christi TX": (7, 2),
    "Boston MA-RI-NH-CT (RI Part)": (7, 3),
    "Beaumont TX": (7, 4),
    "Salt Lake City UT": (-95, -2),
    "Lake Charles-Jennings LA": (7, -6),
}
SHORT_LABELS = {
    "Dallas-Fort Worth TX-OK (TX Part)": "Dallas–Fort Worth",
    "Minneapolis-St. Paul MN-WI (MN Part)": "★ Minneapolis–St. Paul",
    "Boston MA-RI-NH-CT (MA Part)": "★ Boston (MA)",
    "New York NY-NJ-CT-PA (NY Part)": "★ New York (NY)",
    "Chicago IL-IN-WI (IL Part)": "★ Chicago (IL)",
    "New York NY-NJ-CT-PA (NJ Part)": "★ New York (NJ)",
    "Boston MA-RI-NH-CT (RI Part)": "Boston (RI Part)",
}

labels_df = metros[
    metros["is_top15"]
    | metros["faf_name"].isin(
        ["Corpus Christi TX", "Boston MA-RI-NH-CT (RI Part)",
         "Beaumont TX", "Salt Lake City UT", "Lake Charles-Jennings LA"]
    )
]
for _, row in labels_df.iterrows():
    lbl = SHORT_LABELS.get(row["faf_name"], row["faf_name"])
    dx, dy = CUSTOM_OFFSETS.get(row["faf_name"], (6, 4))
    weight = "bold" if row["is_shortlist"] else "normal"
    ax.annotate(
        lbl,
        (row["emp_growth_pct"], row["tons_growth_pct"]),
        fontsize=7.5,
        fontweight=weight,
        xytext=(dx, dy),
        textcoords="offset points",
        arrowprops={"arrowstyle": "-", "color": "#94A3B8", "lw": 0.6}
        if abs(dx) > 15 or abs(dy) > 11
        else None,
    )

legend_handles = [
    Line2D([0], [0], marker="o", color="w", label="Top-5 Shortlist (tightest Top-15 hubs)",
           markerfacecolor="#1B7837", markeredgecolor="black", markersize=9),
    Line2D([0], [0], marker="o", color="w", label="Top-15 Below Benchmark (oversupply risk)",
           markerfacecolor="#C0392B", markeredgecolor="black", markersize=9),
    Line2D([0], [0], marker="o", color="w", label="Small / Specialized Above Parity (non-Top-15)",
           markerfacecolor="#2563EB", markeredgecolor="black", markersize=7),
    Line2D([0], [0], marker="o", color="w", label="Other U.S. Metros",
           markerfacecolor="#D1D5DB", markeredgecolor="black", markersize=6),
    Line2D([0], [0], color="black", linestyle="--", linewidth=1.1,
           label="45° Parity (freight growth = job growth)"),
]
ax.legend(handles=legend_handles, loc="upper right", fontsize=8, frameon=True)
ax.text(
    0.015, 0.97,
    "Above 45° line = freight outran labor\n"
    "Note: 6 of 9 blue dots had negative freight growth\n"
    "(jobs simply fell faster); dotted lines = 0% growth.\n"
    "Bubble size = 2023 inbound truck tons.",
    transform=ax.transAxes, va="top", fontsize=8,
    bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "alpha": 0.85, "edgecolor": "#CBD5E1"},
)
ax.set_title(
    "Every Top-15 Freight Hub Added Capacity Faster Than Cargo, 2018–2023\n"
    "(Top-5 shortlist in green are closest to parity; small above-parity hubs lack flagship scale)",
    fontsize=11.5, fontweight="bold",
)
ax.set_xlabel("Trucking + warehousing job growth (%)")
ax.set_ylabel("Inbound truck tonnage growth (%)")
plt.tight_layout()
plt.savefig(BASE_DIR / "best_1_where_freight_outruns_labor.png", dpi=150)
plt.show()
