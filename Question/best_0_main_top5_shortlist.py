"""
ANLY 615 — BEST CHART, Main Question
Which 5 of the top 15 FAF metros (by 2023 inbound truck tons) have the largest
Freight–Labor Gap Index?
Gap = % growth in truck tons − % growth in 484+493 jobs

Answer chart: one ranked horizontal bar of the Gap Index, top 5 highlighted
in green, with the national gap drawn as a benchmark line.
Uses the prepared CSVs in FAF_BTS, QCEW, and CrossWalk.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
YEARS = list(range(2018, 2024))

# ---------------------------------------------------------------------------
# 1. LOAD & BUILD THE ANSWER TABLE
# ---------------------------------------------------------------------------
faf = pd.read_csv(
    PROJECT_DIR / "FAF_BTS" / "fact_faf_truck_2018_2023.csv",
    dtype={"dms_dest": str},
)
qcew = pd.read_csv(
    PROJECT_DIR / "QCEW" / "fact_qcew_2018_2023.csv",
    dtype={"area_fips": str},
)
crosswalk = pd.read_csv(
    PROJECT_DIR / "CrossWalk" / "xwalk_region_county.csv",
    dtype={"area_fips": str, "faf_region_id": str},
)
regions = pd.read_csv(
    PROJECT_DIR / "FAF_BTS" / "dim_faf_region.csv",
    dtype={"faf_region_id": str},
)

faf["faf_zone"] = faf["dms_dest"].str.zfill(3)
if faf["is_preliminary"].astype(str).str.lower().eq("true").any():
    raise ValueError("The freight input contains preliminary data.")
freight = (faf[faf["year"].between(YEARS[0], YEARS[-1])]
           .groupby(["faf_zone", "year"], as_index=False)["tons_thousand"]
           .sum()
           .rename(columns={"tons_thousand": "tons_k"}))

qcew["area_fips"] = qcew["area_fips"].str.zfill(5)
qcew["industry_code"] = pd.to_numeric(
    qcew["industry_code"],
    errors="raise").astype(int).astype(str)
qcew = qcew[
    qcew["own_code"].eq(5)
    & qcew["industry_code"].isin(["484", "493"])
    & ~qcew["area_fips"].str.endswith("999")
    & ~qcew["area_fips"].str[:2].isin(["72", "78"])
]
employment = qcew.pivot_table(
    index=["area_fips", "industry_code"],
    columns="year",
    values="annual_avg_emplvl",
    aggfunc="first",
).reindex(columns=YEARS)
missing_years = employment.isna().sum(axis=1)
balanced = (
    employment[YEARS[0]].notna()
    & employment[YEARS[-1]].notna()
    & (missing_years <= 2)
)
employment = employment.interpolate(axis=1, limit=2, limit_area="inside")
employment = employment.loc[balanced].stack().rename("emp_total").reset_index()

crosswalk["area_fips"] = crosswalk["area_fips"].str.zfill(5)
crosswalk["faf_zone"] = crosswalk["faf_region_id"].str.zfill(3)
employment = employment.merge(
    crosswalk[["area_fips", "faf_zone"]],
    on="area_fips",
    how="left",
    validate="many_to_one",
)
if employment["faf_zone"].isna().any():
    raise ValueError("Some QCEW counties have no FAF region in the crosswalk.")
labor = (employment.groupby(["faf_zone", "year"], as_index=False)["emp_total"]
         .sum())

regions["faf_zone"] = regions["faf_region_id"].str.zfill(3)
region_names = regions.set_index("faf_zone")["faf_region_name_short"]
crosswalk["is_metro"] = crosswalk["cfs_area_name"].str.contains(
    "CFS Area", case=False, na=False
)
metro_by_zone = crosswalk.groupby("faf_zone")["is_metro"].any()
region_year = freight.merge(labor, on=["faf_zone", "year"], how="left")

national = region_year.groupby("year")[["tons_k", "emp_total"]].sum()
growth = (national.loc[2023] / national.loc[2018] - 1) * 100
national_gap = growth["tons_k"] - growth["emp_total"]

start = region_year[region_year["year"] == 2018].set_index("faf_zone")
end = region_year[region_year["year"] == 2023].set_index("faf_zone")
gap = pd.DataFrame(index=end.index)
gap["faf_name"] = gap.index.map(region_names)
gap["tons_k_2023"] = end["tons_k"]
gap["tons_growth_pct"] = (end["tons_k"] / start["tons_k"] - 1) * 100
gap["emp_growth_pct"] = (end["emp_total"] / start["emp_total"] - 1) * 100
gap["gap_index"] = gap["tons_growth_pct"] - gap["emp_growth_pct"]
gap["is_metro"] = metro_by_zone.reindex(gap.index).fillna(False)

top15 = (gap[gap["is_metro"]]
         .sort_values("tons_k_2023", ascending=False)
         .head(15)
         .sort_values("gap_index", ascending=False))
top15 = top15.set_index("faf_name")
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

# ---------------------------------------------------------------------------
# 2. THE ANSWER CHART (pandas .plot)
# ---------------------------------------------------------------------------
colors = top15["shortlist"].map({True: "seagreen", False: "lightgray"})
ax = top15["gap_index"].plot.barh(
    figsize=(10, 6), color=colors, edgecolor="black")
ax.invert_yaxis()                                     # rank 1 at the top
ax.axvline(0, color="black", linewidth=1)
ax.axvline(national_gap, color="red", linestyle="--",
           label=f"U.S. gap ({national_gap:.1f} pts)")
for i, value in enumerate(top15["gap_index"]):
    ax.text(value - 1, i, f"{value:.1f}", va="center", ha="right", fontsize=8)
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
chart_path = BASE_DIR / "best_0_main_top5_shortlist.png"
plt.savefig(chart_path, dpi=150)
print(f"Chart saved to {chart_path}")
plt.show()
