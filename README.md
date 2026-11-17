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
├── CrossWalk/                         # County-to-FAF region crosswalk builder and source workbooks
├── FAF_BTS/                           # FAF freight data preparation and loading
├── QCEW/                              # QCEW labor data preparation, schema, and loading
├── Question/                          # Analytical question scripts and generated executive charts
├── carrier_size_query.sql             # Trucking & warehousing establishment vs. job counts
├── cdl_commodity_mix.sql              # Inbound truck tons by region, commodity, and year
├── cdl_region_year_panel.sql          # Annual panel for CDL opportunity evaluation
├── cdl_school_opportunity_query.sql   # CDL training-market demand screen
├── gap_index_query.sql                 # Regional views and Freight–Labor Gap Index ranking
├── remainder_sensitivity_check.sql     # Sensitivity check excluding state remainder areas
├── suppressed_coverage_check.sql       # QCEW data suppression coverage by region
├── trucking_vs_warehousing_query.sql   # Trucking vs. warehousing employment growth comparison
├── trucking_vs_warehousing_trend.sql   # Annual trends in trucking vs. warehousing employment
└── README.md                          # Project overview and repository guide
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

Each data and analysis folder has its own README with its workflow, file descriptions,
source details, and run instructions:

- [CrossWalk/README.md](./CrossWalk/README.md)
- [FAF_BTS/README.md](./FAF_BTS/README.md)
- [QCEW/README.md](./QCEW/README.md)
- [Question/README.md](./Question/README.md)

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
- `carrier_size_query.sql` queries establishments and employment by FAF region,
  industry (NAICS 484 and 493), and year (2018–2023) to assess average worksite
  size and carrier fragmentation over time.
- `trucking_vs_warehousing_query.sql` compares 2018–2023 employment growth in
  trucking (drivers) versus warehousing to examine hiring shifts within
  regional logistics sectors.
- `trucking_vs_warehousing_trend.sql` provides annual employment time series for
  trucking versus warehousing to evaluate long-term compositional shifts.

## Core Questions and Visualizations (`Question/`)

The `Question/` directory contains the production Python scripts that answer
the project's core analytical questions, create executive visualizations, and
evaluate market dynamics:

| Script | Business Question & Analytical Focus | Method & Output |
|---|---|---|
| `00_clean_data.py` | Diagnostic audits, suppression handling, and data pipeline verification for Question scripts. | Audits data quality, linear gap interpolation, and saves cleaned inputs. |
| `best_0_main_top5_shortlist.py` | **Main Question:** Which 5 of the top 15 FAF metros (by 2023 inbound tons) have the largest Freight–Labor Gap Index? | Ranked horizontal bar chart comparing the top 15 metros to national benchmark. Output: `best_0_main_top5_shortlist.png`. |
| `best_1_where_freight_outruns_labor.py` | **Q1:** In which metropolitan freight regions is inbound tonnage demand growing faster than local logistics labor? | Scatter plot of job growth vs. freight tonnage growth against a 45° parity line. Output: `best_1_where_freight_outruns_labor.png`. |
| `best_2_commodity_facility_type.py` | **Q2:** What warehouse and facility types (Cold-Chain, High-Value Secure, General Dry Storage) do top regions require? | 100% stacked bar chart of inbound warehousable tons by SCTG commodity category. Output: `best_2_commodity_facility_type.png`. |
| `best_3_labor_tightness.py` | **Q3:** Where is logistics labor market pressure tightest across the United States? | Quadrant scatter of workload increase (tons per job) vs. real CPI-adjusted wage growth. Output: `best_3_labor_tightness.png`. |
| `best_4_regions_to_avoid.py` | **Q4:** Which freight regions show negative gaps (potential labor oversupply / freight decline) to avoid or treat cautiously? | Dumbbell chart comparing freight growth against employment growth across major markets. Output: `best_4_regions_to_avoid.png`. |
| `question_5_trucking_sites_VS_jobs.py` | **Q5:** Is trucking splitting into many small carriers while average worksite size contracts? | Indexed time series ($2018=100$) of employer establishments (+36%) vs. jobs (+4%). Output: `question_5_trucking_sites_VS_jobs.png`. |

See the [Question/README.md](./Question/README.md) for full script documentation, run commands, and interpretation guides.

## CDL School Opportunity Screening & Interactive Dashboard

The repository also provides a live-database workflow evaluating Commercial Driver's
License (CDL) training school expansion opportunities. Because national freight
tonnage was flat from 2018 to 2023 while driver pay surged +23%, this model
identifies markets that are **"Growing and Paying Up"**:

- **Opportunity Quadrant** (`best_6_cdl_market_quadrant.py`): Plots 81 city markets
  with $\ge 500$ trucking jobs by jobs added vs. wage growth above national average.
- **Interactive Dashboard** (`cdl_dashboard.py`): Streamlit web application with
  tunable scoring weights, animated bubble charts, and commodity mix drill-downs.
- **Live Database Connection** (`cdl_db.py`): Shared helper querying Aiven MySQL
  live via SQLAlchemy with `pd.read_sql()`.

Run CDL tools from the repository root:

```powershell
python -m pip install pandas matplotlib seaborn sqlalchemy pymysql streamlit plotly
python Question\question_5_trucking_sites_VS_jobs.py
```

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
