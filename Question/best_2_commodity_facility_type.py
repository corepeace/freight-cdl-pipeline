"""
Freight–Labor Analytics — Q2: Which commodity groups drive demand in each top
region, and does a site need cold-chain, secure (high-value), or general dry
storage?

Answer chart: 100% stacked bar of each top-15 region's WAREHOUSABLE inbound
truck tons (bulk like gravel and fuel removed) by storage class, shortlist
first.

Data flow (production architecture: live cloud MySQL queries, no static CSV exports):
  1. Connect to Aiven MySQL with SQLAlchemy engine (TLS encrypted).
  2. Query fact_faf, dim_sctg, fact_qcew, xwalk_region_county, and dim_faf_region
     directly into Pandas via pd.read_sql().
  3. Classify commodities and plot 100% stacked bar in matplotlib.
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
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
# Connect live to Aiven MySQL using centralized TLS connection engine
engine = get_engine()
with engine.connect() as conn:
    # 1A. Inbound truck tonnage by commodity (sctg2) and destination zone:
    faf = pd.read_sql(
        text("SELECT dms_dest, sctg2, year, tons_thousand, is_preliminary FROM fact_faf WHERE is_preliminary = 0"),
        conn,
    )
    # 1B. Commodity metadata descriptions:
    sctg = pd.read_sql(
        text("SELECT sctg2, commodity_title FROM dim_sctg"),
        conn,
    )
    # 1C. County employment in private trucking & warehousing (484 & 493):
    qcew = pd.read_sql(
        text("SELECT area_fips, own_code, industry_code, year, annual_avg_emplvl FROM fact_qcew WHERE own_code = 5 AND industry_code IN ('484', '493')"),
        conn,
    )
    # 1D. County-to-FAF region bridge table:
    crosswalk = pd.read_sql(
        text("SELECT area_fips, faf_region_id FROM xwalk_region_county"),
        conn,
    )
    # 1E. FAF region descriptive names:
    regions = pd.read_sql(
        text("SELECT faf_region_id, faf_region_name_short, faf_region_name FROM dim_faf_region"),
        conn,
    )
engine.dispose()

# Standardize destination and commodity codes with zero-padding
faf["faf_zone"] = faf["dms_dest"].str.zfill(3)
faf["sctg2"] = faf["sctg2"].str.zfill(2)
faf = (faf[faf["year"].between(YEARS[0], YEARS[-1])]
       .rename(columns={"tons_thousand": "tons_k"}))

# ---------------------------------------------------------------------------
# 2. OPERATIONAL COMMODITY CLASSIFICATION (STORAGE CLASS RULES)
# ---------------------------------------------------------------------------
# Standardize SCTG commodity codes to 2-digit strings
sctg["sctg2"] = sctg["sctg2"].str.zfill(2)
sctg = sctg.rename(columns={"commodity_title": "commodity"})

# Group commodities into operational real-estate storage classes:
# - COLD-CHAIN: Perishables, agricultural products, dairy, meat, seafood (Codes 01, 03, 05, 07)
# - SECURE / HIGH-VALUE: Electronics, pharmaceuticals, motorized precision equipment (Codes 08, 09, 21, 35, 38)
# - BULK (NON-WAREHOUSE): Raw un-warehousable commodities like gravel, sand, coal, crude petroleum
# - GENERAL DRY: Standard consumer packaged goods and dry manufactured items (Default)
COLD_CHAIN = {"01", "03", "05", "07"}
SECURE_HIGH_VALUE = {"08", "09", "21", "35", "38"}
BULK_NON_WAREHOUSE = {
    "02", "04", "10", "11", "12", "13", "14", "15", "16", "17",
    "18", "19", "22", "25", "31", "41",
}
sctg["storage_class"] = np.select(
    [sctg["sctg2"].isin(COLD_CHAIN), sctg["sctg2"].isin(SECURE_HIGH_VALUE),
     sctg["sctg2"].isin(BULK_NON_WAREHOUSE)],
    ["Cold-chain", "Secure / high-value", "Bulk (non-warehouse)"],
    default="General dry",
)

# ---------------------------------------------------------------------------
# 3. IDENTIFY TOP 15 FREIGHT METROS & TOP 5 SHORTLIST
# ---------------------------------------------------------------------------
# Aggregate annual truck freight by destination zone
freight = faf.groupby(["faf_zone", "year"], as_index=False)["tons_k"].sum()

# Clean and balance county logistics employment (NAICS 484 + 493)
qcew["area_fips"] = qcew["area_fips"].str.zfill(5)
qcew["industry_code"] = pd.to_numeric(
    qcew["industry_code"],
    errors="raise").astype(int).astype(str)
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

# Map county employment up to FAF freight zones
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

# Compute 5-year growth rates and Gap Index to identify the top 15 metros
regions["faf_zone"] = regions["faf_region_id"].str.zfill(3)
region_names = regions.set_index("faf_zone")["faf_region_name_short"]
regions["is_metro"] = regions["faf_region_name"].str.contains(
    "CFS Area", case=False, na=False)
metro_by_zone = regions.set_index("faf_zone")["is_metro"]

region_year = freight.merge(labor, on=["faf_zone", "year"], how="left")
start = region_year[region_year["year"] == 2018].set_index("faf_zone")
end = region_year[region_year["year"] == 2023].set_index("faf_zone")

gap = pd.DataFrame(index=end.index)
gap["faf_name"] = gap.index.map(region_names)
gap["tons_k_2023"] = end["tons_k"]
gap["gap_index"] = ((end["tons_k"] / start["tons_k"] - 1) * 100
                    - (end["emp_total"] / start["emp_total"] - 1) * 100)
gap["is_metro"] = metro_by_zone.reindex(gap.index).fillna(False).astype(bool)
gap = gap.reset_index()

# Sort top 15 freight metros by shortlist Gap Index order
top15 = (gap[gap["is_metro"]]
         .sort_values("tons_k_2023", ascending=False)
         .head(15)
         .sort_values("gap_index", ascending=False))
order = top15["faf_name"].tolist()
shortlist = order[:5]

# ---------------------------------------------------------------------------
# 4. WAREHOUSABLE COMMODITY MIX & 100% SHARE NORMALIZATION
# ---------------------------------------------------------------------------
# Merge 2023 freight flows with commodity categories and top 15 metros
df = (faf[faf["year"] == 2023]
      .merge(sctg, on="sctg2")
      .merge(top15[["faf_zone", "faf_name"]], on="faf_zone"))

# CRITICAL FILTER: Remove non-warehousable bulk freight (gravel, natural sands, coal, fuel)
# so the analysis strictly reflects distribution center and warehouse space demand.
df = df[df["storage_class"] != "Bulk (non-warehouse)"]

# Pivot total inbound warehousable tons by region and storage class
classes = ["Cold-chain", "Secure / high-value", "General dry"]
mix = (
    df.pivot_table(
        index="faf_name",
        columns="storage_class",
        values="tons_k",
        aggfunc="sum",
    )[classes]
    .reindex(order)
)

# Normalize row totals into 100% percentage shares
mix = mix.div(mix.sum(axis=1), axis=0) * 100

print(
    "=== TABLE: % OF WAREHOUSABLE INBOUND TRUCK TONS "
    "BY STORAGE CLASS, 2023 ==="
)
print(mix.round(1).to_string())

print(
    "\n=== TABLE: TOP 3 WAREHOUSABLE COMMODITIES "
    "IN EACH SHORTLISTED REGION ==="
)
top3 = (df[df["faf_name"].isin(shortlist)]
        .sort_values("tons_k", ascending=False)
        .groupby("faf_name").head(3)
        .sort_values(["faf_name", "tons_k"], ascending=[True, False]))
print(top3[["faf_name", "commodity", "storage_class", "tons_k"]].round(
    0).to_string(index=False))

# ---------------------------------------------------------------------------
# 2. THE ANSWER CHART (pandas .plot)
# ---------------------------------------------------------------------------
mix.index = [f"★ {n}" if n in shortlist else n for n in mix.index]
ax = mix.plot.barh(stacked=True, figsize=(11, 6.5), edgecolor="white",
                   color=["#4C9BE8", "#C0504D", "#E8B04C"])
ax.invert_yaxis()
benchmark = mix["Cold-chain"].mean()
ax.axvline(benchmark, color="navy", linestyle="--", linewidth=1,
           label=f"Avg. cold-chain share ({benchmark:.0f}%)")
for i, (cold, secure) in enumerate(
        zip(mix["Cold-chain"], mix["Secure / high-value"])):
    ax.text(cold / 2, i, f"{cold:.0f}%", ha="center",
            va="center", fontsize=7, color="white")
ax.set_title(
    "What a Distribution Center Would Handle: Warehousable Inbound "
    "Truck Tons, 2023\n"
    "(★ = shortlisted top 5; bulk freight such as gravel and fuel removed)"
)
ax.set_xlabel("Share of warehousable inbound truck tons (%)")
ax.set_ylabel("")
ax.set_xlim(0, 100)
ax.legend(bbox_to_anchor=(1.01, 1), loc="upper left", title="Storage class")
plt.tight_layout()
plt.savefig(BASE_DIR / "best_2_commodity_facility_type.png", dpi=150)
plt.show()
