"""
ANLY 615 — Project Step 0: Clean and Combine the Raw Data
Freight–Labor Gap: Where Freight Demand Is Outrunning Logistics Labor
(2018–2023)

Inputs (in ./raw_data, exactly as unzipped):
  FAF/fact_faf_truck_2018_2023.csv          inbound truck tons by FAF zone,
                                            SCTG, and year
  FAF/FAF5_metadata.xlsx                    FAF zone and SCTG commodity names
  raw data source/qcew_{year}_naics_*.csv   BLS QCEW annual averages,
                                            NAICS 484 and 493
  CrossWalk/list1_2020.xls                  Census county -> CBSA / CSA
                                            delineation
  CrossWalk/CFS-area-code-FAF5-zone-id.xlsx BTS CFS area -> FAF5 zone lookup

Cleaning plan (from the formal proposal memo):
  1. Read every code column as text so leading zeros survive ("06037", "01").
  2. QCEW: keep private ownership (own_code 5) at the county level (agglvl 75).
     Suppressed cells (disclosure_code "N") show 0 jobs; set them to NULL,
     never 0.
  3. Fill gaps of one or two years inside a county's own series by linear
     interpolation (flagged). Drop series that are suppressed in 2018 or 2023,
     or for more than two years, and report how much coverage each region
     loses.
  4. Build the crosswalk county FIPS -> CBSA/CSA -> CFS area -> FAF5 zone.
  5. Sum counties up to FAF zones and compute the Freight–Labor Gap Index.

Outputs (in ./clean_data): cleaned tables used by every question script.
Charts are saved to ./charts.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

# Set a clean visual theme for all charts
sns.set_theme(style="whitegrid")
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw_data"
FAF_DIR = RAW_DIR / "FAF"
QCEW_DIR = RAW_DIR / "raw data source"
XWALK_DIR = RAW_DIR / "CrossWalk"
CLEAN_DIR = BASE_DIR / "clean_data"
CHART_DIR = BASE_DIR / "charts"
CLEAN_DIR.mkdir(exist_ok=True)
CHART_DIR.mkdir(exist_ok=True)

START_YEAR, END_YEAR = 2018, 2023
YEARS = list(range(START_YEAR, END_YEAR + 1))
MAX_GAP_YEARS = 2  # interpolate at most two suppressed years inside a series


def build_audit_table(df):
    """Creates a compact data quality audit table for rapid inspection."""
    audit = pd.DataFrame({
        "Data_Type": df.dtypes,
        "Missing_Count": df.isna().sum(),
        "Missing_Pct": (df.isna().mean() * 100).round(1),
        "Unique_Values": df.nunique(),
    })
    return audit


def save_and_show(file_name):
    """Saves the current chart to ./charts and then displays it."""
    plt.tight_layout()
    plt.savefig(CHART_DIR / file_name, dpi=150, bbox_inches="tight")
    plt.show()
    plt.close()


def pct_growth(new, old):
    """Return percent growth, or NULL if the base is missing or zero."""
    return np.where((old > 0) & pd.notna(new), (new - old) / old * 100, np.nan)


# ---------------------------------------------------------------------------
# 1. LOAD RAW DATA (EVERY CODE COLUMN AS TEXT) & DIAGNOSTIC TABLES
# ---------------------------------------------------------------------------
faf_raw = pd.read_csv(
    FAF_DIR / "fact_faf_truck_2018_2023.csv",
    dtype={"dms_dest": str, "sctg2": str, "is_preliminary": str},
)

qcew_files = sorted(QCEW_DIR.glob("qcew_*_naics_*.csv"))
qcew_raw = pd.concat(
    [pd.read_csv(
        f,
        dtype={
            "area_fips": str,
            "own_code": str,
            "industry_code": str,
            "agglvl_code": str,
            "size_code": str,
            "qtr": str,
            "disclosure_code": str,
        },
    )
     for f in qcew_files],
    ignore_index=True,
)

cfs_lookup_raw = pd.read_excel(
    XWALK_DIR /
    "CFS-area-code-FAF5-zone-id.xlsx",
    dtype=str)
cbsa_raw = pd.read_excel(XWALK_DIR / "list1_2020.xls", header=2, dtype=str)
meta = pd.read_excel(
    FAF_DIR /
    "FAF5_metadata.xlsx",
    sheet_name=None,
    dtype=str)

print("=== TABLE 1: DATA QUALITY AUDIT — FAF INBOUND TRUCK FLOWS ===")
print(build_audit_table(faf_raw))
print(
    f"Rows: {len(faf_raw):,} | Exact duplicate rows: "
    f"{faf_raw.duplicated().sum()}\n"
)

print("=== TABLE 2: DATA QUALITY AUDIT — QCEW (ALL 12 FILES STACKED) ===")
qcew_audit_cols = [
    "area_fips",
    "own_code",
    "industry_code",
    "agglvl_code",
    "year",
    "disclosure_code",
    "annual_avg_estabs",
    "annual_avg_emplvl",
    "total_annual_wages",
    "avg_annual_pay",
]
print(build_audit_table(qcew_raw[qcew_audit_cols]))
print(f"Files: {len(qcew_files)} | Rows: {len(qcew_raw):,} | "
      f"Exact duplicate rows: {qcew_raw.duplicated().sum()}\n")

print(
    "=== TABLE 3: QCEW ROWS BY AGGREGATION LEVEL & OWNERSHIP "
    "(DOUBLE-COUNT TRAP) ==="
)
level_names = {
    "15": "15 National",
    "45": "45 Metro (MSA)",
    "55": "55 State",
    "75": "75 County"}
own_names = {
    "1": "Federal",
    "2": "State gov",
    "3": "Local gov",
    "5": "Private"}
level_check = pd.crosstab(
    qcew_raw["agglvl_code"].map(level_names),
    qcew_raw["own_code"].map(own_names),
    margins=True,
)
print(level_check, "\n")


# ---------------------------------------------------------------------------
# 2. CLEAN QCEW: PRIVATE OWNERSHIP, COUNTY LEVEL, SUPPRESSED -> NULL
# ---------------------------------------------------------------------------
qcew = qcew_raw[(qcew_raw["own_code"] == "5") & (
    qcew_raw["agglvl_code"] == "75")].copy()

# Drop "Unknown / undefined" county codes (xx999) and territories not
# covered by FAF
qcew = qcew[~qcew["area_fips"].str.endswith("999")]
qcew = qcew[~qcew["area_fips"].str[:2].isin(["72", "78"])]

qcew["year"] = qcew["year"].astype(int)
qcew["is_suppressed"] = qcew["disclosure_code"].fillna("").str.strip().eq("N")

# Suppressed cells show 0 jobs and $0 wages: convert them to NULL, never 0
value_cols = ["annual_avg_emplvl", "total_annual_wages", "avg_annual_pay"]
qcew[value_cols] = qcew[value_cols].astype(float)
qcew.loc[qcew["is_suppressed"], value_cols] = np.nan
qcew["annual_avg_estabs"] = qcew["annual_avg_estabs"].astype(
    float)  # never suppressed

qcew = qcew.rename(columns={
    "annual_avg_estabs": "estabs",
    "annual_avg_emplvl": "employment",
    "total_annual_wages": "total_wages",
    "lq_annual_avg_emplvl": "emp_location_quotient",
})[
    [
        "area_fips",
        "industry_code",
        "year",
        "estabs",
        "employment",
        "total_wages",
        "avg_annual_pay",
        "emp_location_quotient",
        "is_suppressed",
    ]
]

key = ["area_fips", "industry_code", "year"]
print(
    "Duplicate county x industry x year keys after filtering: "
    f"{qcew.duplicated(key).sum()}\n"
)

print(
    "=== TABLE 4: SUPPRESSION RATE BY INDUSTRY & YEAR "
    "(PRIVATE COUNTIES) ==="
)
suppression = pd.pivot_table(
    qcew,
    values="is_suppressed",
    index="industry_code",
    columns="year",
    aggfunc="mean",
).mul(100).round(1)
suppression.index = suppression.index.map({"484": "484 Truck transport",
                                           "493": "493 Warehousing"})
print(suppression, "\n")

# Interpolate short gaps inside each county series, then decide what to
# keep.
emp_wide = qcew.pivot_table(
    index=["area_fips", "industry_code"],
    columns="year",
    values="employment",
    aggfunc="first",
).reindex(columns=YEARS)
wage_wide = qcew.pivot_table(
    index=["area_fips", "industry_code"],
    columns="year",
    values="total_wages",
    aggfunc="first",
).reindex(columns=YEARS)

series_info = pd.DataFrame({
    "years_missing": emp_wide.isna().sum(axis=1),
    "has_start": emp_wide[START_YEAR].notna(),
    "has_end": emp_wide[END_YEAR].notna(),
})
series_info["in_balanced_panel"] = (
    series_info["has_start"] & series_info["has_end"]
    & (series_info["years_missing"] <= MAX_GAP_YEARS)
)

emp_filled = emp_wide.interpolate(
    axis=1,
    limit=MAX_GAP_YEARS,
    limit_area="inside")
wage_filled = wage_wide.interpolate(
    axis=1, limit=MAX_GAP_YEARS, limit_area="inside")

print("=== TABLE 5: COUNTY SERIES KEPT VS. DROPPED (BALANCED-PANEL RULE) ===")
series_info["status"] = np.select(
    [series_info["in_balanced_panel"] & (series_info["years_missing"] == 0),
     series_info["in_balanced_panel"]],
    ["Kept: fully disclosed", "Kept: 1–2 years interpolated"],
    default="Dropped: suppressed at endpoint or >2 years",
)
print(
    pd.crosstab(
        series_info["status"],
        series_info.index.get_level_values("industry_code"),
        margins=True,
    ),
    "\n",
)

emp_long = emp_filled.stack(future_stack=True).rename("employment_filled")
wage_long = wage_filled.stack(future_stack=True).rename("total_wages_filled")
qcew = (qcew.set_index(key)
        .join(emp_long.rename_axis(key))
        .join(wage_long.rename_axis(key))
        .reset_index())
qcew = qcew.merge(series_info[["in_balanced_panel"]].reset_index(),
                  on=["area_fips", "industry_code"], how="left")
qcew["in_balanced_panel"] = qcew["in_balanced_panel"].fillna(
    False).astype(bool)
qcew["is_interpolated"] = qcew["employment"].isna(
) & qcew["employment_filled"].notna()


# ---------------------------------------------------------------------------
# 3. BUILD THE CROSSWALK: COUNTY -> CBSA / CSA -> CFS AREA -> FAF5 ZONE
# ---------------------------------------------------------------------------
cbsa = cbsa_raw.dropna(subset=["FIPS State Code", "FIPS County Code"]).copy()
cbsa["area_fips"] = cbsa["FIPS State Code"].str.zfill(
    2) + cbsa["FIPS County Code"].str.zfill(3)
cbsa = cbsa.rename(
    columns={
        "CBSA Code": "cbsa_code",
        "CBSA Title": "cbsa_title",
        "CSA Code": "csa_code",
        "County/County Equivalent": "county_name",
        "State Name": "state_name",
    }
)
cbsa = cbsa[["area_fips",
             "county_name",
             "state_name",
             "cbsa_code",
             "cbsa_title",
             "csa_code"]]

# Vintage fix: CFS 2017 areas use older metro codes. Knoxville's CSA was
# renumbered 314 -> 315 between delineations, so map the new code back.
CSA_VINTAGE_FIX = {"315": "314"}
cbsa["csa_code"] = cbsa["csa_code"].replace(CSA_VINTAGE_FIX)

cfs = cfs_lookup_raw.rename(
    columns={
        "STFIPS": "state_fips",
        "CFSMA": "cfs_ma",
        "FAF": "faf_zone",
        "SHORTNAME": "faf_short_name",
    }
)
cfs["faf_zone"] = cfs["faf_zone"].str.zfill(3)
cfs["state_fips"] = cfs["state_fips"].str.zfill(2)

# Every county that appears in QCEW (plus every CBSA county) needs a zone
counties = pd.DataFrame({"area_fips": sorted(
    set(qcew["area_fips"]) | set(cbsa["area_fips"]))})
counties = counties.merge(cbsa, on="area_fips", how="left")
counties["state_fips"] = counties["area_fips"].str[:2]

# CFS areas are coded with a 3-digit CSA code or a 5-digit CBSA code
# (99999 = rest of state)
cfs_by_csa = cfs[cfs["cfs_ma"].str.len() == 3][["state_fips",
                                                "cfs_ma", "faf_zone"]]
cfs_by_cbsa = cfs[(cfs["cfs_ma"].str.len() == 5) & (cfs["cfs_ma"] != "99999")][
    ["state_fips", "cfs_ma", "faf_zone"]]
cfs_rest = cfs[cfs["cfs_ma"] == "99999"][["state_fips", "faf_zone"]]

counties = counties.merge(
    cfs_by_csa.rename(columns={"cfs_ma": "csa_code", "faf_zone": "zone_csa"}),
    on=["state_fips", "csa_code"], how="left")
counties = counties.merge(
    cfs_by_cbsa.rename(
        columns={
            "cfs_ma": "cbsa_code",
            "faf_zone": "zone_cbsa"}),
    on=["state_fips", "cbsa_code"], how="left")
counties = counties.merge(cfs_rest.rename(columns={"faf_zone": "zone_rest"}),
                          on="state_fips", how="left")

# Manual override: New Jersey has no "rest of state" zone. Warren County
# (34041) is in the Allentown PA-NJ metro, outside both NJ CFS areas, so it
# goes to the adjacent New York (NJ part) zone.
MANUAL_ZONE = {"34041": "341"}
counties["zone_manual"] = counties["area_fips"].map(MANUAL_ZONE)

counties["faf_zone"] = (
    counties["zone_csa"]
    .fillna(counties["zone_cbsa"])
    .fillna(counties["zone_manual"])
    .fillna(counties["zone_rest"])
)
counties["match_type"] = np.select(
    [counties["zone_csa"].notna(), counties["zone_cbsa"].notna(),
     counties["zone_manual"].notna(), counties["zone_rest"].notna()],
    ["CSA match", "CBSA match", "Manual override", "Rest of state"],
    default="No FAF zone",
)
crosswalk = counties[counties["faf_zone"].notna()].drop(
    columns=["zone_csa", "zone_cbsa", "zone_manual", "zone_rest"])

print("=== TABLE 6: CROSSWALK MATCH TYPES (COUNTY -> FAF ZONE) ===")
print(crosswalk["match_type"].value_counts().to_frame("Counties"))
print(
    "Counties mapped to more than one zone: "
    f"{crosswalk['area_fips'].duplicated().sum()}"
)
unmatched_cfs = cfs[(cfs["cfs_ma"] != "99999")
                    & ~cfs["faf_zone"].isin(crosswalk["faf_zone"])]
print(f"CFS metro areas that received no county: {len(unmatched_cfs)}")
unmapped_qcew = sorted(set(qcew["area_fips"]) - set(crosswalk["area_fips"]))
print(
    f"QCEW counties without a FAF zone: {len(unmapped_qcew)} "
    f"{unmapped_qcew[:10]}\n"
)

# FAF zone dimension (names cleaned of stray Excel carriage-return codes)
zones = meta["FAF Zone (Domestic)"].rename(columns={
    "Numeric Label": "faf_zone", "Short Description": "faf_name",
    "Long Description": "faf_long_name"})
zones["faf_zone"] = zones["faf_zone"].str.zfill(3)
for col in ["faf_name", "faf_long_name"]:
    zones[col] = (zones[col].str.replace("_x000D_", "", regex=False)
                  .str.replace(r"\s+", " ", regex=True).str.strip())
zones["faf_name"] = zones["faf_name"].str.replace(" CFS Area", "", regex=False)
zones = zones.merge(
    cfs[["faf_zone", "cfs_ma", "faf_short_name"]], on="faf_zone", how="left")
# short chart label
zones = zones.rename(columns={"faf_short_name": "faf_label"})
# "Rest of state" zones are not metros
zones["is_metro"] = zones["cfs_ma"].ne("99999")
zones = zones.drop(columns="cfs_ma")

# SCTG commodity dimension with a storage class used for the facility-type
# question
sctg = meta["Commodity (SCTG2)"].rename(columns={"Numeric Label": "sctg2",
                                                 "Description": "commodity"})
sctg["sctg2"] = sctg["sctg2"].str.zfill(2)
# live animals, produce, meat/seafood, foodstuffs
COLD_CHAIN = {"01", "03", "05", "07"}
# alcohol, tobacco, pharma, electronics, instruments
SECURE_HIGH_VALUE = {"08", "09", "21", "35", "38"}
BULK_NON_WAREHOUSE = {
    "02", "04", "10", "11", "12", "13", "14", "15", "16", "17",
    "18", "19", "22", "25", "31", "41",
}  # grain, minerals, fuels, logs, scrap
sctg["storage_class"] = np.select(
    [sctg["sctg2"].isin(COLD_CHAIN), sctg["sctg2"].isin(SECURE_HIGH_VALUE),
     sctg["sctg2"].isin(BULK_NON_WAREHOUSE)],
    ["Cold-chain", "Secure / high-value", "Bulk (non-warehouse)"],
    default="General dry",
)


# ---------------------------------------------------------------------------
# 4. CLEAN FAF: TEXT CODES, CLEAR UNIT NAMES, COMPLETE GRID (MISSING = 0 FLOW)
# ---------------------------------------------------------------------------
faf = faf_raw.rename(
    columns={
        "dms_dest": "faf_zone",
        "tons_thousand": "tons_k",
        "value_million": "value_musd",
    }
)
faf["faf_zone"] = faf["faf_zone"].str.zfill(3)
faf["sctg2"] = faf["sctg2"].str.zfill(2)
assert faf["is_preliminary"].eq("False").all(), "Preliminary (2024) rows found"
faf = faf[faf["year"].between(START_YEAR, END_YEAR)].drop(
    columns="is_preliminary")
print(
    "Duplicate FAF zone x SCTG x year keys: "
    f"{faf.duplicated(['faf_zone', 'sctg2', 'year']).sum()}"
)

full_grid = pd.MultiIndex.from_product(
    [sorted(faf["faf_zone"].unique()), sorted(faf["sctg2"].unique()), YEARS],
    names=["faf_zone", "sctg2", "year"])
faf = (faf.set_index(["faf_zone", "sctg2", "year"])
       .reindex(full_grid, fill_value=0.0).reset_index())
print(f"FAF rows after completing the zone x SCTG x year grid: {len(faf):,}\n")


# ---------------------------------------------------------------------------
# 5. DIAGNOSTIC CHARTS
# ---------------------------------------------------------------------------

# Chart 1: Suppression heatmap — warehousing is hidden far more often than
# trucking
plt.figure(figsize=(8, 3))
sns.heatmap(
    suppression,
    annot=True,
    fmt=".1f",
    cmap="Reds",
    cbar_kws={
        "label": "% suppressed"})
plt.title(
    "Diagnostic 1: Share of County Cells Suppressed "
    "(disclosure_code = N)"
)
plt.xlabel("Year")
plt.ylabel("NAICS")
save_and_show("clean_01_suppression_heatmap.png")

# Chart 2: County employment distribution (log scale) — reported vs. suppressed
size_check = qcew[qcew["year"] == END_YEAR].copy()
size_check["Cell"] = np.where(
    size_check["is_suppressed"],
    "Suppressed",
    "Reported")
plt.figure(figsize=(8, 4.5))
sns.histplot(
    data=size_check,
    x="estabs",
    hue="Cell",
    bins=40,
    log_scale=True,
    element="step",
    palette={"Reported": "teal", "Suppressed": "tomato"},
)
plt.title(
    f"Diagnostic 2: Establishments per County Cell, {END_YEAR} "
    "(Suppression Hits Small Counties)"
)
plt.xlabel("Establishments in county x industry (log scale)")
plt.ylabel("Number of county cells")
save_and_show("clean_02_suppressed_vs_reported_size.png")

# Chart 3: Crosswalk match types
plt.figure(figsize=(7, 4))
match_counts = crosswalk["match_type"].value_counts().reset_index()
sns.barplot(data=match_counts, x="count", y="match_type", hue="match_type",
            palette="Blues_r", legend=False)
plt.title("Diagnostic 3: How Each County Was Assigned a FAF Zone")
plt.xlabel("Counties")
plt.ylabel("Match type")
save_and_show("clean_03_crosswalk_match_types.png")


# ---------------------------------------------------------------------------
# 6. AGGREGATE TO FAF ZONES & BUILD THE FREIGHT–LABOR GAP INDEX
# ---------------------------------------------------------------------------
qcew = qcew.merge(crosswalk[["area_fips", "faf_zone"]],
                  on="area_fips", how="left")
panel = qcew[qcew["in_balanced_panel"]]

labor = (panel.pivot_table(index=["faf_zone", "year"], columns="industry_code",
                           values="employment_filled", aggfunc="sum")
         .rename(columns={"484": "emp_484", "493": "emp_493"}))
labor["emp_total"] = labor[["emp_484", "emp_493"]].sum(axis=1)
labor["total_wages"] = panel.groupby(["faf_zone", "year"])[
    "total_wages_filled"].sum()
labor["estabs_in_panel"] = panel.groupby(["faf_zone", "year"])["estabs"].sum()
labor["estabs_all"] = qcew.groupby(["faf_zone", "year"])["estabs"].sum()
labor["emp_reported_all"] = qcew.groupby(["faf_zone", "year"])[
    "employment"].sum()  # sensitivity
labor["coverage_pct"] = labor["estabs_in_panel"] / labor["estabs_all"] * 100
labor = labor.reset_index()

freight = faf.groupby(["faf_zone", "year"], as_index=False)[
    ["tons_k", "value_musd"]].sum()

region_year = (freight.merge(labor, on=["faf_zone", "year"], how="left")
               .merge(zones, on="faf_zone", how="left"))
region_year["avg_annual_pay"] = region_year["total_wages"] / \
    region_year["emp_total"]
region_year["tons_per_worker"] = region_year["tons_k"] * \
    1000 / region_year["emp_total"]

start = region_year[region_year["year"] == START_YEAR].set_index("faf_zone")
end = region_year[region_year["year"] == END_YEAR].set_index("faf_zone")

gap = end[["faf_name", "faf_label", "faf_long_name", "is_metro"]].copy()
gap["tons_k_2018"] = start["tons_k"]
gap["tons_k_2023"] = end["tons_k"]
gap["tons_growth_pct"] = pct_growth(end["tons_k"], start["tons_k"])
gap["emp_2018"] = start["emp_total"]
gap["emp_2023"] = end["emp_total"]
gap["emp_growth_pct"] = pct_growth(end["emp_total"], start["emp_total"])
gap["emp_484_growth_pct"] = pct_growth(end["emp_484"], start["emp_484"])
gap["emp_493_growth_pct"] = pct_growth(end["emp_493"], start["emp_493"])
gap["gap_index"] = gap["tons_growth_pct"] - gap["emp_growth_pct"]

# Sensitivity: every reported county each year, with no balanced-panel rule
gap["emp_growth_all_reported_pct"] = pct_growth(
    end["emp_reported_all"], start["emp_reported_all"])
gap["gap_index_all_reported"] = gap["tons_growth_pct"] - \
    gap["emp_growth_all_reported_pct"]

gap["coverage_pct_2023"] = end["coverage_pct"]
gap["avg_pay_2018"] = start["avg_annual_pay"]
gap["avg_pay_2023"] = end["avg_annual_pay"]
gap["pay_growth_pct"] = pct_growth(
    end["avg_annual_pay"],
    start["avg_annual_pay"])
gap["tons_per_worker_2018"] = start["tons_per_worker"]
gap["tons_per_worker_2023"] = end["tons_per_worker"]
gap["tons_per_worker_change_pct"] = pct_growth(
    end["tons_per_worker"], start["tons_per_worker"])
gap["emp_lq_2023"] = (qcew[qcew["year"] == END_YEAR]
                      .groupby("faf_zone")["emp_location_quotient"].median())

metro_rank = gap[gap["is_metro"]]["tons_k_2023"].rank(
    ascending=False, method="first")
gap["tons_2023_rank_metro"] = metro_rank
gap["is_top15"] = gap["tons_2023_rank_metro"] <= 15
gap = gap.reset_index().sort_values(
    ["is_metro", "tons_k_2023"], ascending=[False, False])

print(
    "=== TABLE 7: COVERAGE OF THE TOP 15 METROS "
    "(SHARE OF 2023 ESTABLISHMENTS KEPT) ==="
)
print(gap[gap["is_top15"]][["faf_zone", "faf_name", "coverage_pct_2023"]]
      .round(1).to_string(index=False), "\n")

print(
    "=== TABLE 8: CLEAN GAP TABLE PREVIEW "
    "(TOP 15 METROS BY 2023 INBOUND TRUCK TONS) ==="
)
preview_cols = [
    "faf_name",
    "tons_k_2023",
    "tons_growth_pct",
    "emp_growth_pct",
    "gap_index"]
print(gap[gap["is_top15"]][preview_cols].round(1).to_string(index=False), "\n")

# Chart 4: Coverage check — are any top-15 regions badly hurt by suppression?
top15_cov = gap[gap["is_top15"]].sort_values("coverage_pct_2023")
plt.figure(figsize=(8, 5))
sns.barplot(
    data=top15_cov,
    x="coverage_pct_2023",
    y="faf_name",
    hue="faf_name",
    palette="crest",
    legend=False,
)
plt.axvline(80, color="red", linestyle="--", label="80% coverage")
plt.title("Diagnostic 4: Coverage — % of 2023 Establishments Kept (Top 15)")
plt.xlabel("Coverage (%)")
plt.ylabel("FAF region")
plt.legend()
save_and_show("clean_04_top15_coverage.png")


# ---------------------------------------------------------------------------
# 7. SAVE CLEAN TABLES (CODES STAY TEXT: OPEN WITH dtype=str FOR CODE COLUMNS)
# ---------------------------------------------------------------------------
outputs = {
    "dim_county_faf_crosswalk.csv": crosswalk,
    "dim_faf_zone.csv": zones,
    "dim_sctg_commodity.csv": sctg,
    "fact_qcew_county_clean.csv": qcew,
    "fact_faf_inbound_truck_clean.csv": faf,
    "region_year_panel.csv": region_year,
    "region_gap_index.csv": gap,
}
print("=== TABLE 9: CLEAN FILES WRITTEN ===")
for file_name, table in outputs.items():
    table.to_csv(CLEAN_DIR / file_name, index=False)
    print(f"{file_name:<36} {len(table):>7,} rows  {table.shape[1]:>3} cols")
