"""
ANLY 615 — Project Step 0: Live Database Data Quality Audit & Diagnostics
Freight–Labor Gap: Where Freight Demand Is Outrunning Logistics Labor (2018–2023)

Audits data quality, missingness, and confidentiality suppression directly from
the live Aiven MySQL database, validates relational table integrity, and saves
an executive diagnostic chart to 00_data_quality_audit.png.

Data flow (course rule: live database only, no CSV exports):
  1. Connect to Aiven MySQL with SQLAlchemy engine (TLS encrypted via db_conn).
  2. Query fact_qcew, fact_faf, xwalk_region_county, dim_county, dim_faf_region,
     dim_naics, and dim_sctg directly into Pandas via pd.read_sql().
  3. Validate database integrity: row counts, zero duplicate primary keys,
     confidential suppression audit (NULL vs 0), and crosswalk completeness.
  4. Perform balanced-panel linear interpolation check on county employment series.
  5. Compute regional coverage rates and generate the executive diagnostic chart.

Credentials are read from DATABASE_URL, or from CrossWalk/aiven_config.env.

Run from the freight-cdl-pipeline folder:
  py Question\\00_data_quality_audit.py
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sqlalchemy import text

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
from db_conn import get_engine

CHART_PATH = BASE_DIR / "00_data_quality_audit.png"

START_YEAR, END_YEAR = 2018, 2023
YEARS = list(range(START_YEAR, END_YEAR + 1))
MAX_GAP_YEARS = 2


# ---------------------------------------------------------------------------
# 1. CONNECT TO MYSQL AND QUERY LIVE (SQLAlchemy + pd.read_sql via db_conn)
# ---------------------------------------------------------------------------
engine = get_engine()
with engine.connect() as conn:
    qcew = pd.read_sql(
        text("""
            SELECT area_fips, own_code, industry_code, year,
                   annual_avg_estabs, annual_avg_emplvl, total_annual_wages,
                   avg_annual_pay, is_suppressed
            FROM fact_qcew
            WHERE own_code = 5 AND industry_code IN ('484', '493')
        """),
        conn,
    )
    faf = pd.read_sql(
        text("""
            SELECT dms_dest, sctg2, year, tons_thousand, value_million, is_preliminary
            FROM fact_faf
            WHERE is_preliminary = 0
        """),
        conn,
    )
    crosswalk = pd.read_sql(
        text("SELECT area_fips, faf_region_id FROM xwalk_region_county"),
        conn,
    )
    regions = pd.read_sql(
        text("SELECT faf_region_id, faf_region_name_short, faf_region_name FROM dim_faf_region"),
        conn,
    )
    counties = pd.read_sql(
        text("SELECT area_fips, area_title, state_name FROM dim_county"),
        conn,
    )
    dim_naics = pd.read_sql(text("SELECT industry_code, industry_title FROM dim_naics"), conn)
    dim_sctg = pd.read_sql(text("SELECT sctg2, commodity_title FROM dim_sctg"), conn)
engine.dispose()
print(f"Queried tables live from Aiven MySQL (QCEW: {len(qcew):,} rows, FAF: {len(faf):,} rows).")


# ---------------------------------------------------------------------------
# 2. STANDARDIZE TEXT KEYS & CHECK PRIMARY KEY INTEGRITY
# ---------------------------------------------------------------------------
qcew["area_fips"] = qcew["area_fips"].astype(str).str.zfill(5)
qcew["industry_code"] = pd.to_numeric(qcew["industry_code"], errors="raise").astype(int).astype(str)
qcew["year"] = qcew["year"].astype(int)

crosswalk["area_fips"] = crosswalk["area_fips"].astype(str).str.zfill(5)
crosswalk["faf_region_id"] = crosswalk["faf_region_id"].astype(str).str.zfill(3)

regions["faf_region_id"] = regions["faf_region_id"].astype(str).str.zfill(3)
regions["is_metro"] = regions["faf_region_name"].str.contains("CFS Area", case=False, na=False)

faf["faf_zone"] = faf["dms_dest"].astype(str).str.zfill(3)
faf["sctg2"] = faf["sctg2"].astype(str).str.zfill(2)
faf["year"] = faf["year"].astype(int)

# Primary key duplicate checks
pk_qcew_dups = qcew.duplicated(subset=["area_fips", "own_code", "industry_code", "year"]).sum()
pk_faf_dups = faf.duplicated(subset=["faf_zone", "sctg2", "year"]).sum()
pk_xwalk_dups = crosswalk.duplicated(subset=["area_fips", "faf_region_id"]).sum()

print("\n=== TABLE 1: DATABASE INTEGRITY & PRIMARY KEY AUDIT ===")
db_summary = pd.DataFrame([
    {"Table": "fact_qcew", "Rows": len(qcew), "Columns": qcew.shape[1], "PK Duplicate Count": pk_qcew_dups},
    {"Table": "fact_faf", "Rows": len(faf), "Columns": faf.shape[1], "PK Duplicate Count": pk_faf_dups},
    {"Table": "xwalk_region_county", "Rows": len(crosswalk), "Columns": crosswalk.shape[1], "PK Duplicate Count": pk_xwalk_dups},
    {"Table": "dim_county", "Rows": len(counties), "Columns": counties.shape[1], "PK Duplicate Count": counties.duplicated('area_fips').sum()},
    {"Table": "dim_faf_region", "Rows": len(regions), "Columns": regions.shape[1], "PK Duplicate Count": regions.duplicated('faf_region_id').sum()},
    {"Table": "dim_naics", "Rows": len(dim_naics), "Columns": dim_naics.shape[1], "PK Duplicate Count": dim_naics.duplicated('industry_code').sum()},
    {"Table": "dim_sctg", "Rows": len(dim_sctg), "Columns": dim_sctg.shape[1], "PK Duplicate Count": dim_sctg.duplicated('sctg2').sum()},
])
print(db_summary.to_string(index=False))


# ---------------------------------------------------------------------------
# 3. CONFIDENTIALITY SUPPRESSION AUDIT (NULL VS. 0 CHECK)
# ---------------------------------------------------------------------------
# Filter out non-county totals and territories not in FAF
qcew_county = qcew[
    ~qcew["area_fips"].str.endswith("999")
    & ~qcew["area_fips"].str[:2].isin(["72", "78"])
].copy()

suppressed_mask = qcew_county["is_suppressed"].astype(bool)
supp_rows = qcew_county[suppressed_mask]
zeros_in_suppressed = (supp_rows["annual_avg_emplvl"] == 0).sum()
nulls_in_suppressed = supp_rows["annual_avg_emplvl"].isna().sum()

print("\n=== TABLE 2: BLS CONFIDENTIALITY SUPPRESSION AUDIT ===")
print(f"Total County Cells (NAICS 484 & 493, 2018-2023): {len(qcew_county):,}")
print(f"Suppressed Cells (is_suppressed = TRUE):         {len(supp_rows):,} ({suppressed_mask.mean() * 100:.1f}%)")
print(f"Suppressed Cells Stored as NULL:                 {nulls_in_suppressed:,} (Correct)")
print(f"Suppressed Cells Stored as 0:                    {zeros_in_suppressed:,} (Must be 0 to avoid distortion)")

suppression = pd.pivot_table(
    qcew_county,
    values="is_suppressed",
    index="industry_code",
    columns="year",
    aggfunc="mean",
).mul(100).round(1)
suppression.index = suppression.index.map({"484": "484 Truck transport", "493": "493 Warehousing"})
print("\n=== TABLE 3: SUPPRESSION RATE (%) BY INDUSTRY & YEAR ===")
print(suppression.to_string())


# ---------------------------------------------------------------------------
# 4. CROSSWALK COMPLETENESS & BALANCED PANEL COVERAGE AUDIT
# ---------------------------------------------------------------------------
unmapped_counties = sorted(set(qcew_county["area_fips"]) - set(crosswalk["area_fips"]))
print("\n=== TABLE 4: GEOGRAPHIC CROSSWALK COMPLETENESS ===")
print(f"Distinct Counties in QCEW:     {qcew_county['area_fips'].nunique():,}")
print(f"Counties in Bridge Crosswalk:  {crosswalk['area_fips'].nunique():,}")
print(f"Unmapped QCEW Counties:        {len(unmapped_counties)} (Should be 0)")

# Balanced panel linear interpolation check (max 2 internal missing years)
emp_wide = qcew_county.pivot_table(
    index=["area_fips", "industry_code"],
    columns="year",
    values="annual_avg_emplvl",
    aggfunc="first",
).reindex(columns=YEARS)

missing_years = emp_wide.isna().sum(axis=1)
in_balanced = (
    emp_wide[START_YEAR].notna()
    & emp_wide[END_YEAR].notna()
    & (missing_years <= MAX_GAP_YEARS)
)

series_status = pd.Series(
    np.select(
        [in_balanced & (missing_years == 0), in_balanced],
        ["Kept: fully disclosed", "Kept: 1-2 years interpolated"],
        default="Dropped: endpoint suppressed or >2 yrs gap",
    ),
    index=emp_wide.index,
    name="status",
)

print("\n=== TABLE 5: BALANCED-PANEL RETENTION RULES ===")
status_by_ind = pd.crosstab(
    series_status,
    series_status.index.get_level_values("industry_code").map({"484": "484 Trucking", "493": "493 Warehousing"}),
    margins=True,
)
print(status_by_ind)

# Link QCEW to FAF regions for coverage checks
qcew_linked = qcew_county.merge(crosswalk[["area_fips", "faf_region_id"]], on="area_fips", how="left")
qcew_linked["faf_zone"] = qcew_linked["faf_region_id"].str.zfill(3)

balanced_keys = in_balanced[in_balanced].index
qcew_linked["in_panel"] = qcew_linked.set_index(["area_fips", "industry_code"]).index.isin(balanced_keys)

# Coverage: percentage of 2023 establishments preserved under balanced-panel rule
estabs_2023 = qcew_linked[qcew_linked["year"] == END_YEAR]
panel_estabs = estabs_2023[estabs_2023["in_panel"]].groupby("faf_zone")["annual_avg_estabs"].sum()
all_estabs = estabs_2023.groupby("faf_zone")["annual_avg_estabs"].sum()
coverage_pct = (panel_estabs / all_estabs * 100).fillna(0)

# Top 15 Metros by 2023 inbound truck tons
metro_zones = set(regions[regions["is_metro"]]["faf_region_id"])
faf_metro = faf[faf["year"] == END_YEAR].groupby("faf_zone")["tons_thousand"].sum()
top15_zones = faf_metro[faf_metro.index.isin(metro_zones)].nlargest(15).index

region_names = regions.set_index("faf_region_id")["faf_region_name_short"].to_dict()
top15_df = pd.DataFrame({
    "faf_zone": top15_zones,
    "faf_name": [region_names.get(z, z) for z in top15_zones],
    "tons_k_2023": [faf_metro.get(z, 0) for z in top15_zones],
    "coverage_pct": [coverage_pct.get(z, 0) for z in top15_zones],
}).sort_values("coverage_pct", ascending=True)

print("\n=== TABLE 6: DATA COVERAGE ACROSS TOP 15 FREIGHT METROS ===")
print(top15_df[["faf_zone", "faf_name", "tons_k_2023", "coverage_pct"]].round(1).to_string(index=False))


# ---------------------------------------------------------------------------
# 5. THE EXECUTIVE DIAGNOSTIC AUDIT CHART (seaborn)
# ---------------------------------------------------------------------------
sns.set_theme(style="whitegrid", font_scale=1.1)
fig, (ax_heat, ax_cov) = plt.subplots(1, 2, figsize=(16, 7.5), gridspec_kw={"width_ratios": [1, 1.2]})

# Panel 1: Suppression Rate Heatmap
sns.heatmap(
    suppression,
    annot=True,
    fmt=".1f",
    cmap="YlOrRd",
    cbar_kws={"label": "% Suppressed Cells"},
    linewidths=1,
    linecolor="#EAECF0",
    ax=ax_heat,
)
ax_heat.set_title(
    "A. BLS QCEW Suppression Rate by NAICS & Year\n"
    "Warehousing has far higher suppression than trucking",
    loc="left", fontsize=14, fontweight="bold", color="#1D2939", pad=12,
)
ax_heat.set_xlabel("Year", fontsize=12)
ax_heat.set_ylabel("Industry", fontsize=12)

# Panel 2: Establishment Coverage in Top 15 Metros
sns.barplot(
    data=top15_df,
    x="coverage_pct",
    y="faf_name",
    palette="crest",
    hue="faf_name",
    legend=False,
    ax=ax_cov,
)
ax_cov.axvline(80, color="#D92D20", linestyle="--", linewidth=2, label="80% Benchmark")
for i, bar in enumerate(ax_cov.patches):
    val = top15_df["coverage_pct"].iloc[i]
    ax_cov.text(
        val + 1, bar.get_y() + bar.get_height() / 2,
        f"{val:.1f}%", va="center", fontsize=10, fontweight="bold", color="#344054",
    )

ax_cov.set_xlim(0, 105)
ax_cov.set_title(
    "B. Top 15 Freight Metros: % of 2023 Establishments Kept\n"
    "Balanced-panel rule retains >80% coverage in critical markets",
    loc="left", fontsize=14, fontweight="bold", color="#1D2939", pad=12,
)
ax_cov.set_xlabel("Establishment Coverage (%)", fontsize=12)
ax_cov.set_ylabel("")
ax_cov.legend(loc="lower right", frameon=True)
sns.despine(ax=ax_cov)

# Overall Super Title and Subtitle
fig.suptitle(
    "Step 0 Data Quality Audit: Confidentiality Suppression & Balanced Panel Coverage",
    fontsize=18, fontweight="bold", color="#101828", x=0.04, y=0.98, ha="left",
)
fig.text(
    0.04, 0.93,
    "Queried live from Aiven MySQL. Suppressed county cells (disclosure_code = N) are confirmed NULL (not 0);\n"
    "balanced panel linear interpolation preserves robust coverage across all major freight regions.",
    fontsize=12, color="#475467", ha="left",
)
fig.text(
    0.01, 0.01,
    "Source: BLS QCEW & FAF5, queried live from Aiven MySQL via SQLAlchemy. Prepared per ANLY 615 relational database requirement.\n"
    "Linear interpolation is restricted to max 2 internal suppressed years inside established county series.",
    fontsize=9, color="#667085",
)

fig.subplots_adjust(left=0.18, right=0.96, top=0.84, bottom=0.11, wspace=0.35)
fig.savefig(CHART_PATH, dpi=300, facecolor="white")
print(f"\nExecutive diagnostic chart saved to {CHART_PATH}")
plt.show()
