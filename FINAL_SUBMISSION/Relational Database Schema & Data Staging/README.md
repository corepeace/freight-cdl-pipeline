# Relational Database Schema & Data Staging

**Platform:** Warehouse Site Check — Freight Demand & Labor Capacity Decision-Intelligence Platform  
**Scope:** Freight (2018–2024 FAF5.7.1), Payroll & CPI-U (2018–2025 BLS QCEW/CPI), Motor Carriers (DOT FMCSA)  
**Database Host:** Azure Database for MySQL 8.0 Flexible Server (`freight-cdl-db.mysql.database.azure.com`, Mandatory TLS 1.2+)

---

## 1. Database Provisioning & Lean Hosting Architecture

- **Host Endpoint:** `freight-cdl-db.mysql.database.azure.com` (`port 3306`, schema `defaultdb`)
- **Engine:** MySQL 8.0 InnoDB with full ACID constraints (`utf8mb4` / `utf8mb4_unicode_ci`)
- **Total Cloud Footprint:** **`71.32 MB`** across **10 normalized tables** (`fact_faf`: `56.20 MB`, `fact_qcew`: `14.55 MB`, dimensions & FMCSA: `0.57 MB`).
- **Lean Pandas-First Strategy:** Raw federal archives (over `650 MB`) are filtered, zero-padded, balanced, and deduplicated locally in Pandas (`build_qcew_enterprise.py`, `build_faf_enterprise.py`, `build_fmcsa_county.py`, `build_region_crosswalk.py`) prior to loading via `load_warehouse.py`.

---

## 2. Canonical Schema Initialization (`schema_mysql.sql`)

All DDL sits in one canonical idempotent file, [`schema_mysql.sql`](./schema_mysql.sql):

- **6 Dimension Tables:** `dim_county` (`3,140` counties), `dim_naics` (`6` logistics & technical/trade school codes), `dim_cpi` (`8` years 2018–2025), `dim_faf_region` (`132` FAF5 zones), `dim_sctg` (`42` commodities + `storage_class`), `dim_mode` (`1` Truck, `2` Rail, `5` Intermodal).
- **1 Spatial Bridge:** `xwalk_region_county` (`3,140` counties mapped `many-to-one` to FAF regions, supporting both legacy 2020 CT counties `09001–09015` and 2024+ CT planning regions `09110–09190`).
- **3 Fact Tables:**
  - `fact_qcew` (`83,850` rows): 2018–2025 private payroll (`own_code = 5`) with canonical balanced-panel columns (`is_bal_2024`, `emp_bal_2024`, `wages_bal_2024`, `is_bal_2025`, `emp_bal_2025`, `wages_bal_2025`, `is_naics22_jump`) and strict `NULL` preservation on BLS `'N'` suppression rows.
  - `fact_faf` (`350,145` rows): 2018–2024 FAF5.7.1 truck/rail/intermodal flows with three explicit `flow_type` values (`domestic`, `import`, `export_staging`) and `is_interzone`.
  - `fact_fmcsa_county` (`3,119` counties): Active USDOT **for-hire** carriers (`1,164,325`), single-truck for-hire owner-operators (`756,406`), drivers, CDL drivers, and bounded 2023–2025 new carrier entries (`115.0k / 108.4k / 109.6k`).

---

## 3. Security & Loading

Credentials stay strictly out of source control in `CrossWalk/db_config.env` (`**/db_config.env` in `.gitignore`). Run `load_warehouse.py` from repository root to validate keys and atomically refresh all 10 tables in Azure MySQL.
