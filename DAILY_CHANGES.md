# Daily Changes

This file records notable changes to the project by date. Dates use the
project's local time (Central Time).

## December 15, 2026

- **Full-Stack Commercial Upgrade & Lean Azure Architecture:**
  - **Extended Federal Data APIs (2018–2025):** Built [`QCEW/build_qcew_enterprise.py`](./QCEW/build_qcew_enterprise.py) (pulling `2018–2025` BLS QCEW NAICS `484, 493, 493110, 493120, 561320, 611519` + annual BLS CPI-U `CUUR0000SA0`), [`FAF_BTS/build_faf_enterprise.py`](./FAF_BTS/build_faf_enterprise.py) (`2018–2024` FAF5.7.1 truck + rail + intermodal, separated SCTG `07` mixed food and removed `01` live animals from cold-chain), and [`QCEW/build_fmcsa_county.py`](./QCEW/build_fmcsa_county.py) (`3,122` counties of active DOT FMCSA carriers & owner-operators).
  - **Lean Pandas-First Warehouse:** Consolidated DDL into a canonical 10-table schema (`FINAL_SUBMISSION/Relational Database Schema & Data Staging/schema_mysql.sql`, removing `fix_faf_schema.sql`) and reloaded Azure MySQL via `load_warehouse.py` (`59.32 MB` total).
  - **Single-Source Analytical Engine & Chart Restructure:** Built [`Question/analytics_core.py`](./Question/analytics_core.py) using symmetric log growth, canonical balanced county panels (`is_bal_2024`/`is_bal_2025`), and annual CPI-U deflation across all SQL queries and the 8 renamed scripts/PNGs (`01_markets_ranked` through `06_smaller_carriers` + 2 `appendix_*` scripts), replacing legacy `best_*`, `question_*`, and `00_data_quality_audit*` files.
  - **Dashboard Overhaul (`dashboard_app.py`):** Rebranded to plain-language Warehouse Site Check tabs (`Which markets?`, `Can you staff it?`, `What should you build?`, `Drivers and economics`), collapsed technical methodology filters, added metro-to-county drill-downs + one-click Markdown Market Memo downloads, and replaced the legacy static NPV headline with an illustrative lease + labor + CapEx + ramp-up tornado sensitivity calculator.

## December 13–14, 2026

- **Enterprise Rebranding & Executive Narrative:** Elevated the repository from an academic project to an enterprise-grade Decision-Intelligence Platform; authored `INDUSTRY_BRIEF.md` (executive thesis, phased wave playbook, and due-diligence FAQ covering truck vs. rail scope, Top 10/15/20 cutoff sensitivity, small/contracting above-parity bubbles, 2018 baseline workload vs. growth, and `Los Angeles` vs. `LA` Louisiana naming). Removed academic course/rubric phrasing across active scripts, READMEs, SQL DDL, notebooks, and presentation slides.
- **Interactive What-If Decision App (`dashboard_app.py`):** Built and verified a live Streamlit + Plotly command center connected to cloud MySQL via `Question/db_conn.py`, featuring real-time sliders for study period, labor scope (`484+493`, `484`, `493`), `Top-N` metro cutoffs (`5–84`), shortlist count (`Top K`), coverage threshold, cargo-mix drill-downs, and an interactive 10-year leased DC financial simulator.
- **Unified Visual Language & Analytical Upgrades:**
  - Redesigned `Question/best_1_where_freight_outruns_labor.py` to align colors with siting tiers (**Green** = Top-5 Shortlist, **Red** = Top-15 Oversupplied/Avoid, **Blue** = small non-Top-15 above-parity hubs), added `0%` crosshairs, legend, collision-free labels, and growing-vs-shrinking split output.
  - Added Top 10 / 15 / 20 cutoff sensitivity output to `Question/best_0_main_top5_shortlist.py`.
  - Added 2018 baseline `tons_per_worker_2018` and unified non-red tight-labor styling in `Question/best_3_labor_tightness.py`.
  - Aligned `Selective entry` to green (`#1B7837`) in `Question/best_4_regions_to_avoid.py`.
  - Regenerated `best_0`, `best_1`, `best_3`, and `best_4` PNGs live against Azure MySQL and embedded the updated visuals and `"Los Angeles"` naming fixes into `FINAL_SUBMISSION/Milestone 3_Presentation.pptx`, `FINAL_SUBMISSION/JP/Milestone 3_Presentation (1).pptx`, and `POWERPINT.pptx`.
- **Cloud Migration to Azure MySQL & Config Hardening:** Provisioned **Azure Database for MySQL 8.0 Flexible Server** (`freight-cdl-db.mysql.database.azure.com`, `defaultdb`, port `3306`), initialized `schema_mysql.sql` + `fix_faf_schema.sql`, and loaded all 7 normalized tables (`31,123` QCEW rows, `32,760` FAF rows, `3,122` crosswalk rows). Renamed credential lookup to provider-neutral `db_config.env` (with `aiven_config.env` fallback), protected `**/db_config.env` and `**/azure_config.env` in `.gitignore`, and removed local scratch files (`.kilo/`, `.virtual_documents/`, `anaconda_projects/`, `Untitled.ipynb`).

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
