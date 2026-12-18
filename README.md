# Warehouse Site Check — Freight Demand, Labor Capacity & Carrier Intelligence (2018–2025)

> **Executive Summary:** Between **2018 and 2024**, warehousable U.S. inter-zone freight plus arriving gateway imports (truck + rail + intermodal; excluding bulk gravel, coal, crude, and live animals) slipped **−2.3 log pts** while logistics hiring surged **+23.7 log pts** (warehousing **+52.2 log pts**), placing the U.S. **Hiring vs. Freight Gap** at **−26.1 log pts**. Powered by a **71.32 MB Azure Database for MySQL 8.0** star schema integrating **BTS FAF5.7.1 (2018–2024)**, **BLS QCEW (2018–2025)**, **BLS CPI-U (2018–2025)**, and **DOT FMCSA Motor Carrier Census**, this platform identifies an unranked six-market top tier (**Minneapolis, Northern New Jersey, Boston, Columbus OH, New York NY Part, and Chicago**) alongside fragmented carrier dynamics (**756,406** for-hire single-truck owner-operators, `65.0%` of `1,164,325` active for-hire USDOT carriers).

Start with [**`INDUSTRY_BRIEF.md`**](./INDUSTRY_BRIEF.md), launch [**`dashboard_app.py`**](./dashboard_app.py) (`.\.venv\Scripts\streamlit.exe run dashboard_app.py`), explore [**`analysis_walkthrough.ipynb`**](./analysis_walkthrough.ipynb), or inspect the analytical suite in [**`Question/README.md`**](./Question/README.md).

> [!IMPORTANT]
> **Exploring technical & trade schools (NAICS 611519, includes CDL)?** See
> [`cdl_school_opportunity_query.sql`](./cdl_school_opportunity_query.sql) and [`Question/06_smaller_carriers.py`](./Question/06_smaller_carriers.py), pairing FMCSA active for-hire carriers & owner-operator density with NAICS `611519` counts. *(Note: NAICS 611519 spans all technical/trade schools rather than CDL-only schools; for strict CDL school audits, cross-check the FMCSA Training Provider Registry.)*

## Data Sources & Cloud Footprint

- **BTS / FHWA FAF5.7.1 (2018–2024):** Filtered in Pandas via [`FAF_BTS/build_faf_enterprise.py`](./FAF_BTS/build_faf_enterprise.py) to modes `1` (Truck), `2` (Rail), and `5` (Intermodal/Multiple), keeping three explicit flow types (`domestic`, `import`, `export_staging`) and inter-zone vs. intrazone flags (`is_interzone`). Inbound = `(flow_type = 'domestic' AND is_interzone = 1) OR flow_type = 'import'` so gateway imports at Los Angeles, Northern NJ, and Houston remain intact (`fact_faf`: `350,145` rows).
- **BLS QCEW & CPI-U (2018–2025):** Pulled via official BLS APIs using [`QCEW/build_qcew_enterprise.py`](./QCEW/build_qcew_enterprise.py) covering NAICS `484`, `493`, `493110`, `493120` (refrigerated warehousing), `561320`, and `611519` with canonical balanced-panel columns (`is_bal_2024`, `is_bal_2025`, `is_naics22_jump`) and annual `dim_cpi`.
- **DOT FMCSA Motor Carrier Census:** Filtered to active US authorized **for-hire** carriers (`classdef like '%AUTHORIZED FOR HIRE%'`, `power_units 1–20,000` with driver-ratio validation excluding GVWR typos) across `3,119` counties (`1,164,325` active for-hire carriers, `756,406` single-truck owner-ops, balanced 2023–2025 new-entrant counts `115.0k / 108.4k / 109.6k`). Built in [`QCEW/build_fmcsa_county.py`](./QCEW/build_fmcsa_county.py).
- **Azure Database for MySQL 8.0 (`71.32 MB` total):** Canonical 10-table star schema in [`sql/schema_mysql.sql`](./sql/schema_mysql.sql) (see [`sql/README.md`](./sql/README.md)) loaded cleanly via [`load_warehouse.py`](./load_warehouse.py).

## Local Rebuild Setup & Environment Variables

```powershell
# Optional: override location of the raw FAF5.7.1 regional ZIP archive before running build_faf_enterprise.py
$env:FAF_ZIP_PATH = "path\to\FAF5.7.1_2018-2024.zip"
.\.venv\Scripts\python.exe .\FAF_BTS\build_faf_enterprise.py
.\.venv\Scripts\python.exe .\QCEW\build_fmcsa_county.py
.\.venv\Scripts\python.exe .\load_warehouse.py
```

## Production Questions & Visualizations (`Question/`)

All scripts share [`Question/analytics_core.py`](./Question/analytics_core.py) as the single source of truth across static charts, SQL views, and `dashboard_app.py`:

| Script | Business Question | Key Output (`Question/`) |
|---|---|---|
| `01_markets_ranked.py` | **Where hiring stayed closest to freight (Top 15)** + Top 10/15/20 check | `01_markets_ranked.png` |
| `02_hiring_vs_freight.py` | **Freight vs. hiring across all 78 qualifying metros** (1:1 parity scatter) | `02_hiring_vs_freight.png` |
| `03_hiring_ahead_of_freight.py` | **Where hiring ran furthest ahead of freight** (6-year log-growth dumbbell) | `03_hiring_ahead_of_freight.png` |
| `04_hardest_to_hire.py` | **Where warehouse workers are hardest to find** (tons/worker + CPI-U real pay) | `04_hardest_to_hire.png` |
| `05_what_gets_stored.py` | **What each market's warehouses store** (perishable cold-chain vs. mixed food vs. secure vs. dry) | `05_what_gets_stored.png` |
| `06_smaller_carriers.py` | **Smaller carriers & for-hire owner-operators** (`2018–2025` NAICS 484 balanced + FMCSA) | `06_smaller_carriers.png` |
| `appendix_data_coverage.py` | **BLS suppression, NAICS22 jump flags & panel coverage audit** | `appendix_data_coverage.png` |
| `appendix_freight_per_payroll.py` | **Warehousable tons per payroll dollar** (`2024` regional freight-to-wage leverage) | `appendix_freight_per_payroll.png` |

## Interactive Dashboard (`dashboard_app.py`)

```powershell
.\.venv\Scripts\streamlit.exe run dashboard_app.py
```

Highlights inside `dashboard_app.py`:
- **4 Clean Tabs:** `Which markets?`, `Can you staff it?`, `What should you build?`, `Drivers and economics`.
- **County Drill-Down:** Inspect county-by-county `2018–2024` jobs, wages, FMCSA for-hire carriers, and single-truck owner-operator shares inside any chosen metro.
- **One-Click Market Memo (PDF & Markdown):** Download formatted **PDF** (`fpdf2`) or **Markdown** market memos showing refrigerated-warehousing (`493120`) county reporting counts alongside demand, workforce, and carrier metrics.
- **Illustrative Lease Calculator:** Compares **Scenario A vs. Scenario B** utilization assumptions with tight-market wage premiums (`+6%` default), volume-scaled labor (`25%` fixed core + `75%` variable headcount at 90% utilization), Year-0 CapEx, Year-1 ramp-up, and a tornado sensitivity chart.

## Run It in the Cloud (No Laptop Needed)

The engine can read the CSVs committed to this repo instead of MySQL. Set `DATA_SOURCE=files` and no database, password or firewall rule is needed.

| Piece | Where it runs | How it updates |
| --- | --- | --- |
| Code + data | This GitHub repo | Commits |
| Export (`export_dashboard_data.py`) | GitHub Actions, `.github/workflows/export-dashboard-data.yml` | "Run workflow" button, quarterly schedule, or a push that changes the engine or data CSVs. Commits `dashboard_data/` only when a number changed. |
| Streamlit app (`dashboard_app.py`) | Streamlit Community Cloud | Redeploys on every push to `main` |
| Claude executive dashboard | Claude artifact | Refreshed from `dashboard_data/` |

**Deploy the app on Streamlit Community Cloud**

1. Sign in at share.streamlit.io with GitHub.
2. Create an app from `corepeace/freight-cdl-pipeline`, branch `main`, main file `dashboard_app.py`.
3. Under **Advanced settings → Secrets**, add `DATA_SOURCE = "files"`.
4. Deploy. Dependencies come from `requirements.txt` in the repo root.

**Run locally in file mode:** `DATA_SOURCE=files streamlit run dashboard_app.py` (PowerShell: `$env:DATA_SOURCE="files"; streamlit run dashboard_app.py`).

New source data (a fresh QCEW or FAF release) still goes through the build scripts; commit the rebuilt CSVs and the workflow exports the dashboard data automatically.

## Security & Large-File Handling

- Database credentials stay strictly local in `CrossWalk/db_config.env` (git-ignored).
- Raw multi-hundred-MB federal ZIP/CSV source extracts remain excluded via `.gitignore`; compact derived CSVs are tracked for reproducibility.

## Work With Me

This project screens U.S. metros for distribution-center siting, labor
tightness and CDL training demand using only free public data and free
cloud tools. I'm actively expanding it: more data sources, deeper
county-level scoring, and custom market studies.

- **Industrial developers, 3PLs, site selectors, or CDL schools:** if you
  want this analysis run for your markets or tailored to your questions,
  let's talk.
- **Data folks:** ideas, bug reports and pull requests are welcome.
  Open an [issue](../../issues) to start.

**Contact:** Habib Chowdhury · [LinkedIn](https://www.linkedin.com/in/habib-chowdhury-a9985b262) · jituchow0080@gmail.com

## Credits

Originally built as a Texas A&M MS Analytics team project with
Jesus Castro and James Sheppard.
