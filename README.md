# Warehouse Site Check — Freight Demand, Labor Capacity & Carrier Intelligence (2018–2025)

> **Executive Summary:** Between **2018 and 2024**, warehousable U.S. inter-zone freight (truck + rail + intermodal; excluding bulk gravel, coal, crude, and live animals) slipped **−2.4 log pts** while logistics hiring surged, placing the U.S. **Hiring vs. Freight Gap** at **−26.1 log pts**. Powered by a compact **59.32 MB** **Azure Database for MySQL 8.0** star schema combining **BTS FAF5.7.1 (2018–2024)**, **BLS QCEW (2018–2025)**, **BLS CPI-U (2018–2025)**, and **DOT FMCSA Motor Carrier Census**, this platform identifies **Minneapolis–St. Paul, Northern New Jersey, Boston, Columbus OH, New York NY Part, and Chicago** as disciplined DC expansion priorities while tracking micro-carrier fragmentation (**1,174,385** single-truck owner-operators, `52.8%` of active carriers).

Start with [**`INDUSTRY_BRIEF.md`**](./INDUSTRY_BRIEF.md), launch [**`dashboard_app.py`**](./dashboard_app.py) (`.\.venv\Scripts\streamlit.exe run dashboard_app.py`), or inspect the analytical suite in [**`Question/README.md`**](./Question/README.md).

> [!IMPORTANT]
> **Exploring CDL training & workforce opportunities?** See
> [`cdl_school_opportunity_query.sql`](./cdl_school_opportunity_query.sql) and [`Question/06_smaller_carriers.py`](./Question/06_smaller_carriers.py), combining BLS NAICS `611519` trade school counts with live DOT FMCSA active carrier & owner-operator density per county.

## Data Sources & Cloud Footprint

- **BTS / FHWA FAF5.7.1 (2018–2024):** Filtered cleanly in Pandas via [`FAF_BTS/build_faf_enterprise.py`](./FAF_BTS/build_faf_enterprise.py) to modes `1` (Truck), `2` (Rail), and `5` (Intermodal/Multiple), preserving domestic+import vs. export staging (`flow_type`) and inter-zone vs. intrazone flags (`is_interzone`). (`fact_faf`: `246,202` rows).
- **BLS QCEW & CPI-U (2018–2025):** Pulled via official BLS APIs using [`QCEW/build_qcew_enterprise.py`](./QCEW/build_qcew_enterprise.py) covering NAICS `484`, `493`, `493110`, `493120` (refrigerated warehousing), `561320`, and `611519` alongside canonical balanced-panel columns (`is_bal_2024`, `is_bal_2025`) and annual `dim_cpi`.
- **DOT FMCSA Motor Carrier Census:** County-level active carriers, single-truck owner-operators (`power_units = 1`), drivers, CDL drivers, and 2023–2025 new carrier entrants pulled via SoQL API in [`QCEW/build_fmcsa_county.py`](./QCEW/build_fmcsa_county.py) (`fact_fmcsa_county`: `3,122` counties).
- **Azure Database for MySQL 8.0 (`59.32 MB` total):** Canonical 10-table star schema in [`FINAL_SUBMISSION/Relational Database Schema & Data Staging/schema_mysql.sql`](./FINAL_SUBMISSION/Relational%20Database%20Schema%20%26%20Data%20Staging/schema_mysql.sql) loaded cleanly via [`load_warehouse.py`](./load_warehouse.py).

## Repository Layout

```text
freight-cdl-pipeline/
├── CrossWalk/                                  # 3,140-county CT-2020 + CT-2024-compatible FAF crosswalk builder
├── FAF_BTS/                                    # Enterprise FAF5.7.1 (2018–2024) builder, SCTG storage classes & dim_mode
├── QCEW/                                       # BLS QCEW (2018–2025), BLS CPI-U, & FMCSA county census builders
├── Question/                                   # analytics_core.py, db_conn.py, 01–06 + appendix scripts & PNGs
├── FINAL_SUBMISSION/                           # Canonical 10-table DDL, decks, and architecture diagrams
├── sql_scripts_archive/                        # Historical exploratory SQL queries
├── dashboard_app.py                            # Live Streamlit + Plotly Warehouse Site Check app
├── load_warehouse.py                           # Pandas-to-Azure MySQL canonical loader
├── INDUSTRY_BRIEF.md                           # Executive brief, market playbook & due-diligence FAQ
├── Codebase & Analysis Pipeline.ipynb          # Master runnable Jupyter notebook
├── q0_gap_index_query.sql                      # Balanced-panel Hiring vs. Freight Gap & carrier density SQL
├── carrier_size_query.sql                      # Canonical balanced 2018–2025 NAICS 484 carrier fragmentation SQL
├── cdl_school_opportunity_query.sql            # Regional demand + NAICS 611519 + FMCSA owner-operator screen SQL
└── README.md
```

## Production Questions & Visualizations (`Question/`)

All scripts import [`Question/analytics_core.py`](./Question/analytics_core.py) as the single source of truth so static charts, SQL views, and [`dashboard_app.py`](./dashboard_app.py) always agree:

| Script | Business Question | Key Output (`Question/`) |
|---|---|---|
| `01_markets_ranked.py` | **Where hiring stayed closest to freight (Top 15)** + Top 10/15/20 cutoff sensitivity | `01_markets_ranked.png` |
| `02_hiring_vs_freight.py` | **Freight vs. hiring across all 78 qualifying metros** (1:1 parity scatter) | `02_hiring_vs_freight.png` |
| `03_hiring_ahead_of_freight.py` | **Where hiring ran furthest ahead of freight** (6-year log-growth dumbbell) | `03_hiring_ahead_of_freight.png` |
| `04_hardest_to_hire.py` | **Where warehouse workers are hardest to find** (tons/worker + CPI-U real pay) | `04_hardest_to_hire.png` |
| `05_what_gets_stored.py` | **What each market's warehouses store** (perishable cold-chain vs. mixed food vs. secure vs. dry) | `05_what_gets_stored.png` |
| `06_smaller_carriers.py` | **Smaller carriers & owner-operators** (`2018–2025` NAICS 484 balanced trend + FMCSA census) | `06_smaller_carriers.png` |
| `appendix_data_coverage.py` | **BLS suppression & panel coverage audit** (`NULL` preservation + ≥80% metro retention) | `appendix_data_coverage.png` |
| `appendix_freight_per_payroll.py` | **Warehousable tons per payroll dollar** (`2024` regional freight-to-wage leverage) | `appendix_freight_per_payroll.png` |

See [`Question/README.md`](./Question/README.md) for methodology details and run commands.

## Interactive Dashboard (`dashboard_app.py`)

Run locally against live Azure MySQL using `uv` / `.venv`:

```powershell
.\.venv\Scripts\streamlit.exe run dashboard_app.py
```

Highlights inside `dashboard_app.py`:
- **4 Plain-Language Tabs:** `Which markets?`, `Can you staff it?`, `What should you build?`, `Drivers and economics`.
- **County Drill-Down:** Inspect county-by-county `2018–2024` logistics jobs, wages, FMCSA active carriers, and single-truck owner-operator shares inside any chosen metro.
- **One-Click Market Memo:** Export an instant Markdown diligence memo (`st.download_button`) for any market.
- **Illustrative Lease Calculator:** Models Year-0 CapEx, Year-1 ramp-up months, loaded local labor payroll, break-even utilization checks, and a ±20% tornado sensitivity chart.

## Security & Large-File Handling

- Database credentials stay strictly local in `CrossWalk/db_config.env` (git-ignored).
- Multi-hundred-MB raw federal ZIP/CSV source archives remain excluded from Git via `.gitignore`, while the compact derived CSVs (`≤11 MB` each) are tracked for reproducibility.
