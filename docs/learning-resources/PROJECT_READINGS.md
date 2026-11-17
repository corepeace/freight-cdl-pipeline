# ANLY 615 Semester Project Learning Map

This guide is for learning how the project scripts fit together. It connects
the course PDFs assigned through the course/Perusall and the professor's
class/homework scripts to the actual freight and labor project files.

The course PDFs teach techniques. The professor's scripts demonstrate those
techniques on practice datasets. The project scripts apply similar ideas to
FAF and QCEW data; the professor's sample data and database settings are not
the project's production data or connection.

The course PDFs are not included in this repository. Use the course/Perusall
to access them; this guide names the relevant weeks so teammates can connect
the lessons to the project without redistributing the readings.

## The project in one view

The project studies how freight activity relates to trucking and warehousing
employment across places and over time. Its prepared data covers 2018-2023.
The workflow is:

1. **Get the source data.** FAF provides truck freight tonnage and value by
   destination region and commodity. QCEW provides county employment and wage
   measures for trucking (NAICS 484) and warehousing (NAICS 493).
2. **Prepare the data with Pandas.** FAF and QCEW scripts filter and clean
   their source data and create normalized CSV files. QCEW suppressed values
   must remain distinguishable from zero.
3. **Align the geography.** The Census/BTS crosswalk maps QCEW counties to
   FAF regions. County and FAF-region rows cannot be compared directly.
4. **Load tables into MySQL/Aiven.** Loaders populate the normalized tables.
   The visualization helper separately reads `fact_faf` for the standalone
   charts.
5. **Analyze in SQL.** Queries aggregate freight and labor measures by region
   and year, then calculate the proposed freight-labor growth comparison or
   screen regions for further CDL-training research.
6. **Visualize and explain.** Standalone scripts create a histogram and
   boxplot. The Streamlit/Plotly file is a separate, early dashboard scaffold.
7. **Interpret cautiously.** These measures can highlight places for further
   investigation; they do not prove a driver shortage or that a CDL school
   would be viable.

## Follow the project files in this order

| Step | Project files | What to learn from them |
|---|---|---|
| 1. Understand the goal | [Pipeline README](<../../README.md>) | The research question, current project structure, and how the folders fit together. |
| 2. Prepare freight data | [FAF README](<../../FAF_BTS/README.md>), [FAF cleaner](<../../FAF_BTS/clean_faf_full.py>), [FAF loader](<../../FAF_BTS/load_faf_normalized.py>) | How source FAF data becomes truck tonnage/value rows by region, commodity, and year, then is loaded. |
| 3. Prepare labor data | [QCEW README](<../../QCEW/README.md>), [QCEW cleaner](<../../QCEW/clean_qcew.py>), [QCEW loader](<../../QCEW/load_qcew_normalized.py>) | How BLS data is filtered to the project years, industries, and counties; why suppressed values are not zero. |
| 4. Map counties to freight regions | [Crosswalk README](<../../CrossWalk/README.md>), [crosswalk builder](<../../CrossWalk/build_region_crosswalk.py>), [crosswalk loader](<../../CrossWalk/load_xwalk_region_county.py>) | How county FIPS keys are matched to FAF regions and how the script checks coverage and duplicates. |
| 5. Compare freight and labor | [Gap Index query](<../../gap_index_query.sql>), [CDL opportunity screen](<../../cdl_school_opportunity_query.sql>) | How SQL joins the normalized tables, aggregates by region/year, and calculates indicators. Read each query's comments and limitations before interpreting its output. |
| 6. Read from the database | [database.py](<../../visualizations/database.py>), [datawrangling.py](<../../visualizations/datawrangling.py>) | How the visualization code asks the shared helper for a table as a Pandas DataFrame. The current chart scripts request `fact_faf`. |
| 7. Make and inspect charts | [histogram.py](<../../visualizations/histogram.py>), [boxplot.py](<../../visualizations/boxplot.py>), [region_trends.py](<../../visualizations/region_trends.py>), [dashboard scaffold](<../../visualizations/visualizations.py>) | How the standalone charts summarize FAF data, how `region_trends.py` rebuilds the Power BI wages/tons/ratio page from FAF + QCEW through the crosswalk, and how the current Streamlit/Plotly scaffold differs from those scripts. |

## Course PDFs & Professor Scripts Connected to the Project

The table below maps every Perusall reading module and professor script (from `Class_HW_Scripts`) directly to where and how those exact concepts are applied in the `freight-cdl-pipeline` project.

| Course Week & Reading | Professor Scripts (In-Class & HW) | Core Technical Concept | Exact Implementation in `freight-cdl-pipeline` |
|---|---|---|---|
| **Week 1:** Data Toolkit & AI Co-Pilot | Environment setup | Reproducible scripts, PEP 8 standards, script-relative path resolution (`Path(__file__).resolve()`). | Found across all scripts (e.g. `build_region_crosswalk.py`, `question_5_trucking_sites_VS_jobs.py`). |
| **Week 2:** Teaching Code to Make Decisions | `credit_determination.py`, `dining_pass.py`, `ticket_kiosk.py` | Boolean masking, conditional filtering, multi-tier if/elif logic. | Filtering `agglvl_code == '75'` & `own_code == 5` in `clean_qcew.py`; screening `is_preliminary == FALSE` in `clean_faf_full.py`. |
| **Week 3:** Loops, Functions & Automation | `wages.py`, `loop_fun.py`, `hailstone_puzzle.py` | Reusable functions, parameterization, automated batch downloads. | Automated multi-year file extraction in `clean_qcew.py`; modular plotting functions in `best_0` through `question_5`. |
| **Week 4:** Collections, JSON & APIs | `pokedex.py`, `aggie_roster.py`, `iss_tracker_demo.py` | Dictionary configuration parsing, credential handling, JSON serialization. | Environment credential loading from `aiven_config.env` / `database_url_from_env()` in `cdl_db.py` and `question_5_trucking_sites_VS_jobs.py`. |
| **Week 5:** Introduction to SQL Basics | `homework_5.sql`, `in_class_5.sql` | Relational tables, `SELECT`, `WHERE`, `ORDER BY`, type constraints. | Dimension queries, table schema definitions in `QCEW/schema_mysql.sql`. |
| **Week 6:** SQL Joins & Aggregations | `homework_6.sql`, `in_class_6.sql` | `INNER JOIN`, `LEFT JOIN`, `GROUP BY`, aggregate functions (`SUM`, `COUNT`), `HAVING`. | Joining `fact_qcew` to `xwalk_region_county` and `dim_faf_region` in `carrier_size_query.sql`, `trucking_vs_warehousing_query.sql`. |
| **Week 7:** Advanced SQL (Subqueries, Views, CTEs) | `homework_7.sql`, `in_class_7.sql` | Common Table Expressions (`WITH`), Window Functions (`PERCENT_RANK`), `CREATE OR REPLACE VIEW`. | CTEs and window percentiles in `cdl_school_opportunity_query.sql`; relational views in `gap_index_query.sql`; annual panel aggregation in `cdl_region_year_panel.sql`. |
| **Week 9:** Pandas Series & DataFrames | `hw_08_video_game_sales.py`, `in_class_08_board_game_analytics.py` | Series manipulation, DataFrame indexing, column calculations, boolean filtering. | Slicing baseline years, calculating growth percentages, and reshaping data in `best_0_main_top5_shortlist.py`. |
| **Week 10:** The Art of Cleaning Data | `hw_09_clean_ecommerce.py`, `in_class_09_patient_intake.py` | Data audits (`audit_ecommerce_data`), string coercion (`pd.to_numeric(..., errors='coerce')`), handling corrupted/sentinel values. | QCEW suppression treatment (`is_suppressed` / `disclosure_code == 'N'` converted to `NULL`); string formatting with `.str.zfill()` in `build_region_crosswalk.py`. |
| **Week 11:** Merging & Relational Transformations | `hw_10_logistics_enrichment.py`, `in_class_10_retail_enrichment.py` | `pd.read_sql()` database ingestion, relational merging with `pd.merge(how='left')`, multi-source data harmonization. | Ingesting SQL live into pandas; 3-tier hierarchical merge (CBSA $\rightarrow$ CSA $\rightarrow$ Remainder) in `build_region_crosswalk.py`. |
| **Week 12:** Visualizing Messy Realities & Quality Diagnostics | `hw_11_ufo_forensics.py`, `demo.py` (Table & Charts Demo) | Compact audit tables (`build_audit_table`), `sns.set_theme(style='whitegrid')`, indexed line plots, categorical boxplots (`Set2`), distribution histograms. | Exact adoption of `build_audit_table` in `Question/00_clean_data.py`; executive indexed styling ($2018=100$) in `question_5_trucking_sites_VS_jobs.py`. |

## How to explain the two standalone charts

- **Histogram:** `histogram.py` sums finalized 2023 FAF truck tonnage across
  commodities for each destination region, then shows how those regional
  totals are distributed. It follows the Pandas/Matplotlib histogram pattern
  from Homework 11.
- **Boxplot:** `boxplot.py` sums tonnage by destination region and year, then
  compares the regional distributions from 2018 through 2023. Its summary CSV
  reports the region count and five-number summary: minimum, first quartile,
  median, third quartile, and maximum. The center line is the median; the box
  covers the middle half of the regional values. Seaborn may show the minimum
  or maximum as a separate outlier point rather than at a whisker endpoint.
  The Seaborn style follows Homework 11.
- **Outliers:** A point beyond the whiskers is a value worth investigating,
  not automatic proof of a data error. The chart does not label those points
  with FAF region names.
- **Region trends:** `region_trends.py` recreates the Power BI page: total
  annual wages, total inbound truck tons, and the tons-to-wages ratio by
  region and year, plus a summary table with the 2018-to-2023 ratio change.
  Its totals match the Power BI table. The top eight regions by 2023 tonnage
  are colored and the rest are gray. The summary CSV adds each region's
  county count and suppressed-row percentage, because suppressed wages are
  left out of the sums and make the ratio look higher.
- The histogram and boxplot use `get_data_as_df("fact_faf")` from `database.py`; that
  database helper is the project-specific connection, not the professor's
  SQLite example. Running the scripts requires the local database settings.

## Important interpretation limits

- FAF is at the FAF-region level; QCEW is at the county level. Use and verify
  the crosswalk before comparing the geographies.
- QCEW suppressed values are unknown, not zero. Check how their missingness
  affects regional employment totals.
- The Gap Index is a difference between two growth rates, not a causal
  explanation of why freight and employment changed.
- Freight and employment indicators can screen places for further research.
  Without CDL-school capacity, enrollment, job openings, and driver-supply
  information, they cannot establish an unmet training need or prove a new
  school would be viable.

## Official data references

- [Bureau of Labor Statistics QCEW](https://www.bls.gov/cew/) for employment,
  wage, industry, and suppression definitions.
- [Bureau of Transportation Statistics](https://www.bts.gov/) for FAF data,
  measures, and regional definitions.
- Record the source title, publisher, URL, and access date when using data or
  definitions in a report or presentation. Access course PDFs through the
  course/Perusall and follow course sharing and copyright requirements.
