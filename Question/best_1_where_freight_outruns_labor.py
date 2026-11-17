"""
ANLY 615 — BEST CHART, Q1: Where is freight outrunning labor?

Answer chart: one scatter of every FAF metro, job growth (x) vs.
truck-ton growth (y).
Points above the dashed 45° line are where freight grew faster than labor.
Uses the prepared CSVs in FAF_BTS, QCEW, and CrossWalk
(same build as best_0 / best_4).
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
faf = pd.read_csv(PROJECT_DIR / "FAF_BTS" / "fact_faf_truck_2018_2023.csv",
                  dtype={"dms_dest": str})
qcew = pd.read_csv(PROJECT_DIR / "QCEW" / "fact_qcew_2018_2023.csv",
                   dtype={"area_fips": str})
crosswalk = pd.read_csv(PROJECT_DIR / "CrossWalk" / "xwalk_region_county.csv",
                        dtype={"area_fips": str, "faf_region_id": str})
regions = pd.read_csv(PROJECT_DIR / "FAF_BTS" / "dim_faf_region.csv",
                      dtype={"faf_region_id": str})

# Freight: inbound truck tons by FAF zone x year
faf["faf_zone"] = faf["dms_dest"].str.zfill(3)
freight = (
    faf[faf["year"].between(YEARS[0], YEARS[-1])]
    .groupby(["faf_zone", "year"], as_index=False)["tons_thousand"]
    .sum()
    .rename(columns={"tons_thousand": "tons_k"})
)

# Labor: private 484 + 493 county jobs, balanced panel, short gaps interpolated
qcew["area_fips"] = qcew["area_fips"].str.zfill(5)
qcew["industry_code"] = pd.to_numeric(
    qcew["industry_code"]).astype(int).astype(str)
qcew = qcew[qcew["own_code"].eq(5)
            & qcew["industry_code"].isin(["484", "493"])
            & ~qcew["area_fips"].str.endswith("999")
            & ~qcew["area_fips"].str[:2].isin(["72", "78"])]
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

# Coverage: share of 2023 reported establishments kept in the balanced panel
estabs23 = qcew[qcew["year"] == 2023].merge(
    crosswalk[["area_fips", "faf_zone"]], on="area_fips")
estabs23["kept"] = (estabs23.set_index(["area_fips", "industry_code"]).index
                    .isin(balanced[balanced].index))
coverage = (
    estabs23[estabs23["kept"]].groupby("faf_zone")["annual_avg_estabs"].sum()
    / estabs23.groupby("faf_zone")["annual_avg_estabs"].sum()
    * 100
)

panel = freight.merge(labor, on=["faf_zone", "year"], how="left")

# Gap index per zone
regions["faf_zone"] = regions["faf_region_id"].str.zfill(3)
crosswalk["is_metro"] = crosswalk["cfs_area_name"].str.contains(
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
gap["is_metro"] = (crosswalk.groupby("faf_zone")["is_metro"].any()
                   .reindex(gap.index).fillna(False).astype(bool))
gap["tons_2023_rank_metro"] = gap.loc[gap["is_metro"], "tons_k_2023"].rank(
    ascending=False, method="first")
gap["is_top15"] = gap["tons_2023_rank_metro"] <= 15

metros = gap[gap["is_metro"] & (gap["coverage_pct_2023"] >= 80)].copy()
metros["freight_outruns_labor"] = metros["gap_index"] > 0

print("=== TABLE: METROS WHERE FREIGHT GREW FASTER THAN LABOR (GAP > 0) ===")
print(metros[metros["freight_outruns_labor"]]
      .sort_values("gap_index", ascending=False)
      [["faf_name",
        "tons_2023_rank_metro",
        "tons_growth_pct",
        "emp_growth_pct",
        "gap_index"]]
      .round(1).to_string(index=False))
print(
    f"\n{metros['freight_outruns_labor'].sum()} of {len(metros)} metros; "
    f"top-15 metros among them: "
    f"{metros.loc[metros['freight_outruns_labor'], 'is_top15'].sum()}"
)

# ---------------------------------------------------------------------------
# 2. THE ANSWER CHART (pandas .plot)
# ---------------------------------------------------------------------------
metros["color"] = "lightgray"
metros.loc[metros["is_top15"], "color"] = "crimson"
metros.loc[metros["freight_outruns_labor"], "color"] = "seagreen"

ax = metros.plot.scatter(
    x="emp_growth_pct",
    y="tons_growth_pct",
    c=metros["color"],
    s=metros["tons_k_2023"] / 800 + 15,
    alpha=0.8,
    edgecolor="black",
    figsize=(10, 6.5),
)
lo, hi = -30, metros["emp_growth_pct"].max() + 5
ax.plot([lo, hi], [lo, hi], "k--", linewidth=1)
ax.fill_between([lo, hi], [lo, hi], 40, color="seagreen", alpha=0.07)
ax.set_xlim(lo, hi)
ax.set_ylim(-20, 25)
labels = metros[metros["is_top15"] | metros["freight_outruns_labor"]]
for _, row in labels.iterrows():
    ax.annotate(
        row["faf_label"],
        (row["emp_growth_pct"], row["tons_growth_pct"]),
        fontsize=7,
        xytext=(4, 3),
        textcoords="offset points",
    )
ax.text(0.02, 0.97, "Above the line = freight outruns labor (green)\n"
        "Red = top 15 by tonnage   |   bubble size = 2023 tons",
        transform=ax.transAxes, va="top", fontsize=9)
ax.set_title("Freight Outran Labor in Only a Few Small Metros, 2018–2023")
ax.set_xlabel("Trucking + warehousing job growth (%)")
ax.set_ylabel("Inbound truck tonnage growth (%)")
plt.tight_layout()
plt.savefig(BASE_DIR / "best_1_where_freight_outruns_labor.png", dpi=150)
plt.show()
