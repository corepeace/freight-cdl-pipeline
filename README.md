# Freight + labor analysis pipeline

This repository contains a reproducible analytics pipeline for connecting
regional freight activity with labor-market conditions in trucking and
warehousing. It integrates freight-flow and employment data, standardizes
them across time, and maps county-level labor measures to freight regions.
The resulting data can help analysts identify geographic and industry gaps
between freight demand and workforce capacity to inform operational planning,
workforce investment, and regional strategy.

## Learning the project scripts

The [ANLY 615 learning map](./docs/learning-resources/PROJECT_READINGS.md)
connects the project workflow to the course PDF topics and the professor's
class and homework examples. The course PDFs remain in the course/Perusall
and are not copied into this repository.

> [!IMPORTANT]
> **Exploring CDL school opportunities?** Start with
> [`cdl_school_opportunity_query.sql`](./cdl_school_opportunity_query.sql).
> It ranks FAF regions using trucking employment and freight activity to
> highlight areas for further investigation. It is a demand screen—not proof
> of an unmet training need or a viable school location. CDL school locations
> and capacity or enrollment data are needed to assess underserved areas.

## Project data

- **FAF** measures freight flows, including truck tonnage and value by
  destination region and commodity.
- **QCEW** measures county-level establishments, employment, and wages for
  private-sector trucking (NAICS 484) and warehousing (NAICS 493).
- Both prepared datasets cover **2018–2023**. FAF regions and QCEW counties
  are different geographic units; geographic comparisons require a
  documented crosswalk or aggregation method.

## Repository layout

```text
freight-cdl-pipeline/
├── CrossWalk/  # county-to-FAF region crosswalk builder and source workbooks
├── FAF_BTS/    # FAF freight data preparation and loading
├── QCEW/       # QCEW labor data preparation and loading
├── cdl_school_opportunity_query.sql  # CDL training-market demand screen
├── gap_index_query.sql  # Builds regional views and ranks freight-labor gaps
├── remainder_sensitivity_check.sql  # Gap Index sensitivity check
├── suppressed_coverage_check.sql    # QCEW suppression coverage by FAF region
└── README.md   # Project overview and repository guide
```

## County-to-FAF crosswalk

Install the crosswalk dependencies with
`python -m pip install -r .\CrossWalk\requirements.txt`, then, after building
`QCEW/dim_county.csv`, run
`python .\CrossWalk\build_region_crosswalk.py` from the repository root.
Use the same Python executable for installation and execution. The Census
inputs include both `.xlsx` and legacy `.xls` workbooks, so the script uses
`openpyxl` and `python-calamine` respectively.
The script uses the Census and BTS workbooks in `CrossWalk/`, writes
`CrossWalk/xwalk_region_county.csv`, and validates that each in-scope QCEW
county has exactly one FAF region. Puerto Rico, the U.S. Virgin Islands, and
QCEW's synthetic unknown-area rows are excluded. The output's `area_fips` and
`faf_region_id` columns align with the bridge-table keys in
`QCEW/schema_mysql.sql`; the other columns document the mapping. The `.xls`
Connecticut delineation uses pandas' `calamine` engine; `.xlsx` files use
`openpyxl`.

Each data folder has its own README with its workflow, file descriptions,
source details, and run instructions:

- [CrossWalk/README.md](./CrossWalk/README.md)
- [FAF_BTS/README.md](./FAF_BTS/README.md)
- [QCEW/README.md](./QCEW/README.md)

## Analysis SQL

The root SQL files are analysis queries that use the loaded FAF and QCEW
tables; they do not build or load the prepared datasets:

- `gap_index_query.sql` first checks the stored QCEW industry-code values,
  then creates views aggregating private trucking and warehousing
  employment, and inbound truck tonnage, by FAF region and year. Its main
  query calculates the 2018–2023 freight-tonnage growth percentage minus
  employment growth percentage (the Gap Index), identifies the 15 regions
  with the most 2023 inbound tonnage, and returns the five with the highest
  Gap Index. Review the industry-code check before relying on its `484` and
  `493` filters.
- `cdl_school_opportunity_query.sql` ranks FAF regions on trucking
  employment, employment growth, inbound truck tonnage, and tonnage growth.
  It is an initial demand-indicator screen, not a measure of CDL-school
  availability or proof of school viability; school locations and capacity
  data would be needed to identify underserved areas.
- `cdl_region_year_panel.sql` returns one row per FAF region per year
  (2018–2023): NAICS 484 trucking jobs, establishments, wages, QCEW
  suppression counts, and inbound truck tons/value. It feeds the CDL
  quadrant chart and dashboard; growth rates and scores are computed in
  pandas so the dashboard sliders don't re-query the database.
- `cdl_commodity_mix.sql` returns inbound truck tons by region, SCTG2
  commodity, and year (2018, 2023) for the dashboard drill-down.
- `remainder_sensitivity_check.sql` recalculates the 2018–2023 difference
  between freight-tonnage growth and employment growth (the Gap Index),
  excluding regions whose names start with `Remainder of`. It reports the
  five highest Gap Index values among the 15 regions with the most 2023
  inbound truck tonnage. It requires the `vw_region_labor_annual` and
  `vw_region_inbound_truck_tons` views created by `gap_index_query.sql` and
  the `dim_faf_region` table to already exist. The name filter does not
  exclude whole-state regions that lack the `Remainder of` prefix.
- `suppressed_coverage_check.sql` reports the percentage of suppressed
  QCEW county-industry-year rows among rows present in `fact_qcew`, for
  private trucking (NAICS 484) and warehousing (NAICS 493), grouped by FAF
  region, and returns the 20 regions with the highest suppression
  percentage. It requires the loaded `fact_qcew`, `xwalk_region_county`, and
  `dim_faf_region` tables. Despite the SQL comment's mention of missing
  coverage, this query measures suppression among present rows; it does not
  count missing rows or estimate coverage against an expected total.

## CDL school opportunity charts (live database only)

Course rule: every chart script connects to MySQL with SQLAlchemy and
loads data with `pd.read_sql()`. No CSV exports are used as inputs.
Credentials come from `DATABASE_URL` or the git-ignored
`CrossWalk/aiven_config.env`.

| Script (in `Question/`) | Business question | Output |
|---|---|---|
| `best_6_cdl_market_quadrant.py` | Which city markets are adding trucking jobs **and** raising pay faster than the U.S.? | `best_6_cdl_market_quadrant.png` (slide chart, top 10 labelled) |
| `cdl_dashboard.py` | Same, interactive: tunable score weights, animated 2018→2023 bubble chart, score breakdown, per-market trends and commodity mix | Streamlit app |
| `best_5_cdl_school_opportunity.py` | Freight growth vs job growth for all regions (gap view) | `cdl_growth_gap_story.png` |
| `cdl_db.py` | Shared connection, region labels, metrics, and score | — |

Run from the repository root:

```powershell
py -m pip install pandas matplotlib sqlalchemy pymysql streamlit plotly
py Question\best_6_cdl_market_quadrant.py
py -m streamlit run Question\cdl_dashboard.py
```

All of these are screens. They do not measure existing CDL schools,
capacity, enrolment, or tuition.

## Safe handling and data availability

- Local database credential files (`aiven_config.env`) are excluded. Never
  commit passwords, tokens, or other secrets.
- Large raw QCEW and FAF extracts are excluded from Git because some exceed
  GitHub's 100 MB per-file limit. Keep the raw files locally when running the
  corresponding preparation scripts.
- Processed, smaller CSV outputs and the lookup tables are included for
  reproducibility and inspection.
- BLS QCEW source URL patterns are embedded in `QCEW/clean_qcew.py`.

See each folder's README for exact inputs, download links, and instructions.
