# U.S. Distribution Center Siting & Freight–Labor Decision Intelligence Platform

> **Executive Summary:** Between 2018 and 2023, U.S. trucking and warehousing jobs grew **+28.3%** (warehousing **+67%**) while inbound truck tonnage slipped **−1.5%**. Powered by a live cloud relational database (**Azure Database for MySQL 8.0** / Aiven-compatible) joining **BTS FAF5** freight flows and **BLS QCEW** county labor records, this decision-intelligence platform quantifies where capacity outran cargo—identifying **Minneapolis–St. Paul, Northern New Jersey, Boston, and Chicago** as disciplined DC expansion priorities while flagging oversupplied Sunbelt corridors for short-term leases only.

Start with the executive narrative and industry due-diligence FAQ in [**`INDUSTRY_BRIEF.md`**](./INDUSTRY_BRIEF.md), launch the interactive simulator in [**`dashboard_app.py`**](./dashboard_app.py), or explore the analytical modules in [**`Question/README.md`**](./Question/README.md).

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
├── CrossWalk/                                  # County-to-FAF region crosswalk builder and source workbooks
├── FAF_BTS/                                    # FAF freight data preparation and loading
├── QCEW/                                       # QCEW labor data preparation, schema, and loading
├── Question/                                   # Analytical scripts, db_conn.py, and generated executive charts
├── FINAL_SUBMISSION/                           # Relational DDL (schema_mysql.sql, fix_faf_schema.sql) & presentation deck
├── sql_scripts_archive/                        # Historical and exploratory SQL queries
├── dashboard_app.py                            # Interactive Streamlit + Plotly "What-If" Executive Command Center
├── INDUSTRY_BRIEF.md                           # Executive narrative, siting playbook & industry due-diligence FAQ
├── Codebase & Analysis Pipeline.ipynb          # Master runnable Jupyter notebook with full analytical pipeline
├── database_schema_diagram.png                 # 8-table relational ER diagram (300 DPI high-res)
├── etl_pipeline_diagram.png                    # End-to-end 4-stage ETL architecture diagram (300 DPI high-res)
├── carrier_size_query.sql                      # Trucking & warehousing establishment vs. job counts (Q5)
├── cdl_school_opportunity_query.sql            # CDL training-market demand screen
├── q0_gap_index_query.sql                      # Regional Freight–Labor Gap Index panel (Q0/Q4)
└── README.md                                   # Platform overview and repository guide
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

The root SQL files are core production analysis queries that connect directly to the loaded FAF and QCEW tables:

- `carrier_size_query.sql` queries private trucking and warehousing establishments and employment by FAF region and year (2018–2023). It is executed live by [`Question/question_5_trucking_sites_VS_jobs.py`](./Question/question_5_trucking_sites_VS_jobs.py) to assess average worksite size and carrier fragmentation over time.
- `q0_gap_index_query.sql` joins inbound truck freight (`fact_faf`) with logistics employment (`fact_qcew`) via the geographic crosswalk to calculate the Freight–Labor Gap Index panel for Question 0 and Question 4.
- `cdl_school_opportunity_query.sql` ranks FAF regions on trucking employment, job growth, inbound truck tonnage, and tonnage growth as an initial demand screen for CDL training school expansion.

Historical, exploratory, and ad-hoc sensitivity queries (such as `gap_index_query.sql`, `remainder_sensitivity_check.sql`, `suppressed_coverage_check.sql`, `trucking_vs_warehousing_*.sql`, and intermediate CDL queries) are archived in [`sql_scripts_archive/`](./sql_scripts_archive/).

## Core Questions and Visualizations (`Question/`)

The `Question/` directory contains the production Python scripts that answer
the project's core analytical questions, create executive visualizations, and
evaluate market dynamics:

| Script | Business Question & Analytical Focus | Method & Output |
|---|---|---|
| `00_data_quality_audit.py` | **Step 0:** Live relational database data quality audit, confidentiality suppression verification, and balanced-panel coverage. | Audits primary key integrity, NULL vs 0 suppression, and top 15 metro coverage. Output: `00_data_quality_audit.png`. |
| `best_0_main_top5_shortlist.py` | **Main Question:** Which 5 of the top 15 FAF metros (by 2023 inbound tons) have the largest Freight–Labor Gap Index? | Ranked horizontal bar chart comparing the top 15 metros to national benchmark. Output: `best_0_main_top5_shortlist.png`. |
| `best_1_where_freight_outruns_labor.py` | **Q1:** In which metropolitan freight regions is inbound tonnage demand growing faster than local logistics labor? | Scatter plot of job growth vs. freight tonnage growth against a 45° parity line. Output: `best_1_where_freight_outruns_labor.png`. |
| `best_2_commodity_facility_type.py` | **Q2:** What warehouse and facility types (Cold-Chain, High-Value Secure, General Dry Storage) do top regions require? | 100% stacked bar chart of inbound warehousable tons by SCTG commodity category. Output: `best_2_commodity_facility_type.png`. |
| `best_3_labor_tightness.py` | **Q3:** Where is logistics labor market pressure tightest across the United States? | Quadrant scatter of workload increase (tons per job) vs. real CPI-adjusted wage growth. Output: `best_3_labor_tightness.png`. |
| `best_4_regions_to_avoid.py` | **Q4:** Which freight regions show negative gaps (potential labor oversupply / freight decline) to avoid or treat cautiously? | Dumbbell chart comparing freight growth against employment growth across major markets. Output: `best_4_regions_to_avoid.png`. |
| `question_5_trucking_sites_VS_jobs.py` | **Q5:** Is trucking splitting into many small carriers while average worksite size contracts? | Indexed time series ($2018=100$) of employer establishments (+34%) vs. jobs (+4%). Output: `question_5_trucking_sites_VS_jobs.png`. |
| `question_6_tons_to_wages.py` | **Q6:** Which freight regions move the highest volume of physical cargo per dollar paid to local drivers and warehouse workers? | Ranked horizontal bar chart of freight tonnage per payroll dollar with regex noise stripping. Output: `question_6_tons_to_wages.png`. |

See the [Question/README.md](./Question/README.md) for full script documentation, run commands, and interpretation guides.

## Interactive "What-If" Command Center (`dashboard_app.py`)

In addition to the static executive charts in `Question/`, [dashboard_app.py](./dashboard_app.py) provides an interactive **Streamlit + Plotly** web application connected live to cloud MySQL (`Question/db_conn.py`):

- **Screening Sensitivity Sliders:** Dynamically adjust study years (`2018–2023`), labor scope (`484 + 493`, `484` only, or `493` only), Top-N metro cutoff (`5–84`), shortlist size (`Top K`), and county coverage threshold.
- **10-Year DC Financial Simulator:** Model leased DC size, revenue/sq ft, lease + OpEx, utilization, oversupply pricing discounts, and discount rate live to quantify the NPV advantage of tight vs. oversupplied markets.
- **Workforce & CDL Leverage:** Inspect NAICS 484 carrier fragmentation (`+34%` sites vs. `+4%` jobs, shrinking average site from `11.5` to `8.9` workers) and high-tonnage-per-payroll-dollar CDL corridors alongside [`cdl_school_opportunity_query.sql`](./cdl_school_opportunity_query.sql).

Launch the dashboard locally using `uv` (or your active virtual environment):

```powershell
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe pandas matplotlib sqlalchemy pymysql streamlit plotly
.\.venv\Scripts\streamlit.exe run dashboard_app.py
```

## Safe handling and data availability

- Local database credential files (`db_config.env` / `aiven_config.env`) are excluded. Never
  commit passwords, tokens, or other secrets.
- Large raw QCEW and FAF extracts are excluded from Git because some exceed
  GitHub's 100 MB per-file limit. Keep the raw files locally when running the
  corresponding preparation scripts.
- Processed, smaller CSV outputs and the lookup tables are included for
  reproducibility and inspection.
- BLS QCEW source URL patterns are embedded in `QCEW/clean_qcew.py`.

See each folder's README for exact inputs, download links, and instructions.
