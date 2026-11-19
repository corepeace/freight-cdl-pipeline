# Daily Changes

This file records notable changes to the project by date. Dates use the
project's local time (Central Time).

## November 18, 2026

- Added `Question/question_6_tons_to_wages.py` measuring regional freight load vs. payroll leverage (inbound truck tons per wage dollar) querying live Aiven MySQL with regex noise-stripping and type casting. Generated `Question/question_6_tons_to_wages.png`.
- Embedded the complete, syntax-highlighted SQL DDL statements for `schema_mysql.sql` and `fix_faf_schema.sql` (defining all 8 tables, primary keys, foreign keys, and indexes) directly into Cell 0 of `Codebase & Analysis Pipeline.ipynb` and `ANLY615_Final_Project.ipynb`.
- Integrated Question 6 as a core section into the master notebook `Codebase & Analysis Pipeline.ipynb` (Cells 16 and 17), with updated chart and script catalog tables in Cell 0.
- Removed redundant Executive Summary markdown cell from the notebooks per user request to streamline deliverables to purely technical, PEP 8, and live database requirements. Synchronized changes with `ANLY615_Final_Project.ipynb`.
- Synchronized carrier fragmentation figures across all documentation and diagrams to match the live query output (+34% establishments, +4% jobs, average worksite size 11.5 -> 8.9 workers).
- Created dedicated submission directory `Relational Database Schema & Data Staging/` per Part 2 course requirements. Moved `schema_mysql.sql` and `fix_faf_schema.sql` into it.
- Authored comprehensive `Relational Database Schema & Data Staging/README.md` documenting Aiven Cloud MySQL 8.0 provisioning on AWS (`us-east-1`, port 27000, mandatory TLS 1.2+ encryption), schema initialization via MySQL Workbench, complete 8-table relational metadata (5 dimension, 1 bridge, 2 fact tables), and staging verification SQL queries.
- Created `etl_pipeline_diagram.png` (300 DPI high-resolution architecture diagram) visualizing the 4-stage pipeline: Raw Data Extraction -> Python Wrangling & Normalization -> Aiven Cloud MySQL 8.0 Storage -> Live Analytics & Decision Support.
- Created `database_schema_diagram.png` (300 DPI high-resolution entity-relationship diagram) visualizing all 8 relational tables (`dim_county`, `dim_faf_region`, `dim_mode`, `dim_naics`, `dim_sctg`, `xwalk_region_county`, `fact_qcew`, `fact_faf`), their primary/foreign keys, and cardinalities matching live MySQL Workbench structure.
- Finalized master Jupyter Notebook `Codebase & Analysis Pipeline.ipynb` renamed and verified to satisfy all 4 data wrangling rubrics (`.astype()`, `.dropna()`/`.fillna()`, `.drop_duplicates()`, `.apply()`/`pd.merge()`), live SQLAlchemy `pd.read_sql()` connections, and diagnostic/strategic visualizations. All cell outputs cleared for clean distribution.

## November 17, 2026

- Created `Codebase & Analysis Pipeline.ipynb` master runnable Jupyter notebook. It stitches
  together the complete analytical pipeline (Step 0 through Question 5) with executive
  narratives, LaTeX formulas, live Aiven MySQL queries, and inline visualizations.
- Converted all Question scripts (`00_data_quality_audit`, `best_0`, `best_1`, `best_2`, `best_3`,
  `best_4`, `question_5`) to query the Aiven MySQL relational database live via
  SQLAlchemy and `pd.read_sql()`, eliminating local CSV dependencies per the
  ANLY 615 course grading requirement.
- Replaced the legacy local raw CSV script `00_clean_data.py` with
  `Question/00_data_quality_audit.py`, a dedicated live Step 0 Database Data Quality &
  Diagnostics script. It audits primary key integrity, BLS confidentiality suppression
  (NULL vs 0), crosswalk mapping, and balanced-panel coverage directly from Aiven MySQL,
  generating `00_data_quality_audit.png`.
- Organized root SQL queries: preserved active queries (`carrier_size_query.sql`,
  `q0_gap_index_query.sql`, `cdl_school_opportunity_query.sql`) in the repository root
  and moved historical, exploratory, and ad-hoc sensitivity queries to `sql_scripts_archive/`.
- Updated root `README.md` repository layout, SQL analysis catalog, and core
  questions table to align with the active production scripts.
- Added dedicated `Question/README.md` documenting the analytical narrative,
  methodologies, metrics, run instructions, and interpretation limits for
  Questions 0 through 5 (`best_0` through `question_5`).
- Documented live MySQL/SQLAlchemy data flow for `question_5_trucking_sites_VS_jobs.py`
  evaluating carrier fragmentation (+34% sites vs. +4% jobs) and its connection
  to CDL training school demand.

## November 16, 2026

- Live data showed the freight-minus-jobs gap is mostly driven by job changes:
  U.S. truck tons fell 1.5% from 2018 to 2023 while trucking jobs rose 3.6%
  and pay rose 23%. The CDL story was reframed around jobs added and pay
  pressure.
- Added `cdl_region_year_panel.sql` and `cdl_commodity_mix.sql`.
- Added `Question/cdl_db.py` (shared live connection and metrics),
  `Question/best_6_cdl_market_quadrant.py` (slide chart) and
  `Question/cdl_dashboard.py` (Streamlit/Plotly dashboard). All query MySQL
  live with `pd.read_sql()`, per the course requirement; no CSV inputs.
- `Question/best_5_cdl_school_opportunity.py` now uses `cdl_db.py`, flags
  small-base (<500 jobs), rest-of-state and whole-state regions, and fixes
  part-state labels (e.g. "New York metro (PA part)").

## November 15, 2026

- Added `visualizations/region_trends.py`, a pandas/matplotlib version of the
  Power BI wages, tons, and tons-to-wages ratio page. It writes
  `region_trends.png` and `region_trends_summary.csv`; the summary totals
  match the Power BI table. The summary adds county counts and QCEW
  suppression percentages for each region.
- Listed the new script in the learning map (`PROJECT_READINGS.md`).
- Added `visualizations/gap_index_analysis.py`, which uses SQL to pull data,
  pandas to calculate the Gap Index, and matplotlib to draw three charts. Its
  top 5 matches `gap_index_query.sql`.
- Added `visualizations/README.md`, which lists the business questions each
  script answers, how to run the scripts, and the interpretation limits.

## November 5, 2026

- Reviewed the GitHub commit history. No commits dated November 5 were present
  at the time of review.
- The latest project updates in the history are from November 4:
  - Added `cdl_school_opportunity_query.sql`, which ranks FAF regions using
    trucking employment and freight activity as an initial screen for
    potential CDL training opportunities.
  - Updated the root `README.md` to highlight the new query, describe its
    purpose and limitations, and include it in the repository layout.

## November 4, 2026

- Added the CDL school opportunity SQL analysis.
- Updated the root README to document the analysis.
