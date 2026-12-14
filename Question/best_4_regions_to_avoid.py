"""
Freight–Labor Analytics — Q4: Which regions have a negative gap and should
be avoided?

All top-15 metros are negative, so the U.S. gap is the cut-off:
  Avoid / short-term only = gap worse than the U.S. gap
  Selective entry          = negative, but better than the U.S. gap
Answer chart: dumbbell (freight growth vs. job growth) for each top-15
metro, sorted by gap and colored by class. The longer the bar, the bigger
the oversupply.

Data flow (production architecture: live cloud MySQL queries, no static CSV exports):
  1. Connect to Aiven MySQL with SQLAlchemy engine (TLS encrypted).
  2. Query fact_faf, fact_qcew, xwalk_region_county, and dim_faf_region
     directly into Pandas via pd.read_sql().
  3. Calculate gaps and plot dumbbell chart in matplotlib.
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
# Connect live to Aiven Cloud MySQL with TLS encryption
engine = get_engine()
with engine.connect() as conn:
    # 1A. Inbound truck tonnage by destination zone (final audited data):
    faf = pd.read_sql(
        text("SELECT dms_dest, year, tons_thousand, is_preliminary FROM fact_faf WHERE is_preliminary = 0"),
        conn,
    )
    # 1B. County-level employment for private trucking (484) & warehousing (493):
    qcew = pd.read_sql(
        text("SELECT area_fips, own_code, industry_code, year, annual_avg_emplvl FROM fact_qcew WHERE own_code = 5 AND industry_code IN ('484', '493')"),
        conn,
    )
    # 1C. Geographic bridge crosswalk:
    crosswalk = pd.read_sql(
        text("SELECT area_fips, faf_region_id FROM xwalk_region_county"),
        conn,
    )
    # 1D. Metropolitan region descriptive names:
    regions = pd.read_sql(
        text("SELECT faf_region_id, faf_region_name_short, faf_region_name FROM dim_faf_region"),
        conn,
    )
engine.dispose()

# Standardize destination IDs to 3-digit zero-padded strings
faf["faf_zone"] = faf["dms_dest"].str.zfill(3)
freight = (
    faf[faf["year"].between(YEARS[0], YEARS[-1])]
    .groupby(["faf_zone", "year"], as_index=False)["tons_thousand"]
    .sum()
    .rename(columns={"tons_thousand": "tons_k"})
)

# Standardize county FIPS and clean industry codes
qcew["area_fips"] = qcew["area_fips"].str.zfill(5)
qcew["industry_code"] = pd.to_numeric(
    qcew["industry_code"]).astype(int).astype(str)
qcew = qcew[qcew["own_code"].eq(5)
            & qcew["industry_code"].isin(["484", "493"])
            & ~qcew["area_fips"].str.endswith("999")
            & ~qcew["area_fips"].str[:2].isin(["72", "78"])]

# Build balanced panel of logistics employment with bounded linear interpolation
employment = qcew.pivot_table(
    index=["area_fips", "industry_code"],
    columns="year",
    values="annual_avg_emplvl",
    aggfunc="first",
).reindex(columns=YEARS)
balanced = (employment[YEARS[0]].notna() & employment[YEARS[-1]].notna()
            & (employment.isna().sum(axis=1) <= 2))
employment = employment.interpolate(axis=1, limit=2, limit_area="inside")
employment = employment.loc[balanced].stack().rename("emp_total").reset_index()

# Map county employment up to federal FAF freight zones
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

# Merge regional freight tonnage and logistics labor
panel = freight.merge(labor, on=["faf_zone", "year"], how="left")

# --- NATIONAL GAP BENCHMARK ---
# Nationwide freight vs. job growth establishes our objective risk threshold
us = panel.groupby("year")[["tons_k", "emp_total"]].sum()
us_growth = (us.loc[2023] / us.loc[2018] - 1) * 100
us_gap = us_growth["tons_k"] - us_growth["emp_total"]

# --- REGIONAL GAP INDEX & THREE-TIER RISK CLASSIFICATION ---
regions["faf_zone"] = regions["faf_region_id"].str.zfill(3)
regions["is_metro"] = regions["faf_region_name"].str.contains(
    "CFS Area", case=False, na=False)
start = panel[panel["year"] == 2018].set_index("faf_zone")
end = panel[panel["year"] == 2023].set_index("faf_zone")

gap = pd.DataFrame(index=end.index)
gap["faf_name"] = gap.index.map(regions.set_index("faf_zone")[
                                "faf_region_name_short"])
gap["tons_k_2023"] = end["tons_k"]
gap["tons_growth_pct"] = (end["tons_k"] / start["tons_k"] - 1) * 100
gap["emp_growth_pct"] = (end["emp_total"] / start["emp_total"] - 1) * 100
gap["gap_index"] = gap["tons_growth_pct"] - gap["emp_growth_pct"]
gap["is_metro"] = (regions.set_index("faf_zone")["is_metro"]
                   .reindex(gap.index).fillna(False).astype(bool))

# Filter for the 15 largest U.S. freight metros by tonnage, sorted by most negative gap first
top15 = (
    gap[gap["is_metro"]]
    .sort_values("tons_k_2023", ascending=False)
    .head(15)
    .sort_values("gap_index")
    .reset_index(drop=True)
)

# DECISION RULE LOGIC:
# Because national hiring (+28%) far outran freight (-1.5%), all top 15 metros had negative gaps.
# We calibrate against the national benchmark (-29.8 points):
# 1. Prioritize: Positive gap (freight outgrew labor)
# 2. Avoid / short-term only: Gap is WORSE than national benchmark (excess capacity risk)
# 3. Selective entry: Gap is negative, but BETTER than national benchmark (balanced growth)
top15["entry_class"] = top15["gap_index"].apply(
    lambda gap: (
        "Prioritize"
        if gap >= 0
        else ("Avoid / short-term only" if gap < us_gap else "Selective entry")
    )
)

print(
    "=== TABLE: NEGATIVE-GAP CLASSIFICATION, TOP 15 "
    "(MOST NEGATIVE FIRST) ==="
)
print(
    top15[
        [
            "faf_name",
            "tons_growth_pct",
            "emp_growth_pct",
            "gap_index",
            "entry_class",
        ]
    ].round(1).to_string(index=False)
)
print(f"\nU.S. gap (cut-off): {us_gap:.1f} points")
print(top15["entry_class"].value_counts().to_string())

# ---------------------------------------------------------------------------
# 2. THE ANSWER CHART (pandas + matplotlib dumbbell)
# ---------------------------------------------------------------------------
class_colors = {
    "Avoid / short-term only": "#C0392B",
    "Selective entry": "#1B7837",
    "Prioritize": "#1B7837",
}
line_colors = top15["entry_class"].map(class_colors)

fig, ax = plt.subplots(figsize=(10, 6.5))
ax.hlines(top15["faf_name"], top15["tons_growth_pct"], top15["emp_growth_pct"],
          colors=line_colors, linewidth=5, alpha=0.6)
top15.plot.scatter(
    x="tons_growth_pct",
    y="faf_name",
    ax=ax,
    color="steelblue",
    s=70,
    label="Inbound truck tons growth",
    zorder=3,
)
top15.plot.scatter(
    x="emp_growth_pct",
    y="faf_name",
    ax=ax,
    color="black",
    s=70,
    label="Trucking + warehousing job growth",
    zorder=3,
)
for i, row in top15.iterrows():
    ax.text(
        row["emp_growth_pct"] + 2,
        i,
        f"gap {row['gap_index']:.0f}",
        va="center",
        fontsize=8)
ax.axvline(0, color="black", linewidth=0.8)
handles, labels = ax.get_legend_handles_labels()
handles += [plt.Line2D([], [], color=c, linewidth=5, alpha=0.6)
            for c in class_colors.values()][:2]
labels += list(class_colors)[:2]
ax.legend(handles, labels, loc="upper right", fontsize=8)
ax.set_title(
    "Regions to Avoid: Jobs Grew Far Faster Than Freight, 2018–2023\n"
    f"(red = gap worse than the U.S. gap of {us_gap:.1f} pts)"
)
ax.set_xlabel("Growth 2018–2023 (%)")
ax.set_ylabel("")
ax.set_xlim(-15, top15["emp_growth_pct"].max() + 15)
plt.tight_layout()
plt.savefig(BASE_DIR / "best_4_regions_to_avoid.png", dpi=150)
plt.show()
