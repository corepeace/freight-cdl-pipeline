# Analytical Scripts & Executive Charts (`Question/`)

This directory houses the single-source-of-truth Python engine ([`analytics_core.py`](./analytics_core.py)) and 8 focused analytical scripts powered live by **Azure Database for MySQL 8.0** via [`db_conn.py`](./db_conn.py).

Together, they evaluate how **2018–2024 warehousable inbound freight** (FAF5.7.1 truck + rail + intermodal: inter-zone domestic flows plus all gateway imports, excluding bulk) compares with **2018–2025 logistics hiring and wages** (BLS QCEW + CPI-U) and **DOT FMCSA authorized for-hire motor carriers** across **78** qualifying U.S. metropolitan corridors.

---

## Module Catalog

### Shared Engine: `analytics_core.py`
* **`load_warehouse_tables()`** extracts all normalized dimension and fact tables once from MySQL (`fact_faf`, `fact_qcew`, `xwalk_region_county`, `dim_faf_region`, `dim_sctg`, `dim_cpi`, `fact_fmcsa_county`, `dim_county`).
* **`compute_metro_panel(...)`** applies identical balanced-county flags (`is_bal_2024`, `is_bal_2025`), inbound flow logic (`(domestic AND is_interzone = 1) OR import`), warehousable cargo filters, symmetric log-point growth ($\ln(\text{End}/\text{Start}) \times 100$), annual CPI-U wage deflation, and `493120` county reporting counts.

### Core Story Scripts (`01`–`06`)
1. **`01_markets_ranked.py` -> `01_markets_ranked.png`**  
   Ranks the 15 largest warehousable freight markets (`45.7%` of metro tons) against the `−26.1` U.S. benchmark. Highlights the unranked six-market top tier (**Minneapolis −6.8**, **NY NJ −8.4**, **Boston −9.7**, **Columbus OH −11.7**, **NY NY −13.5**, **Chicago −15.4**) and prints Top 10 / 15 / 20 sensitivity checks.
2. **`02_hiring_vs_freight.py` -> `02_hiring_vs_freight.png`**  
   Scatter plot across all **78** qualifying metros (`>= 80%` county establishment coverage) against the `1:1` parity line (`8 of 78` small corridors above parity, all with contracting freight where jobs dropped faster).
3. **`03_hiring_ahead_of_freight.py` -> `03_hiring_ahead_of_freight.png`**  
   Horizontal dumbbell plot comparing `2018–2024` freight vs. job log growth (`Miami −51.4`, `Cleveland −45.8`, `Detroit −45.4`, `Los Angeles −39.8`).
4. **`04_hardest_to_hire.py` -> `04_hardest_to_hire.png`**  
   Pairs `2018` vs `2024` workload intensity (`tons_per_worker`) against CPI-U real pay growth (`dim_cpi` ratio `1.249x`).
5. **`05_what_gets_stored.py` -> `05_what_gets_stored.png`**  
   Separates perishable cold-chain (`SCTG 03, 05`) from mixed/shelf-stable food (`SCTG 07`), high-value/secure (`08, 09, 21, 35, 38`), and general dry freight.
6. **`06_smaller_carriers.py` -> `06_smaller_carriers.png`**  
   Balanced `NAICS 484` establishment (`+27.7%`) vs. jobs (`−1.6%`) across `2018–2025` (`11.7 → 9.0` workers/site), paired with **1,164,325 active for-hire USDOT carriers** (`756,406` single-truck owner-operators, `65.0%`).

### Technical Appendices
- **`appendix_data_coverage.py` -> `appendix_data_coverage.png`**: Audits BLS confidentiality suppression (`19.5%` in `484`, `63.2%` in `493`; `NULL` preserved), verifies `96.1%–100.0%` coverage across all Top-15 metros, and counts `is_naics22_jump` counties (`15` in `484`, `24` in `493`; **0** in any top-tier metro).
- **`appendix_freight_per_payroll.py` -> `appendix_freight_per_payroll.png`**: Ranks corridors moving the highest warehousable tonnage per logistics payroll dollar (`2024`).

---

## How to Run

```powershell
.\.venv\Scripts\python.exe .\Question\01_markets_ranked.py
.\.venv\Scripts\python.exe .\Question\02_hiring_vs_freight.py
.\.venv\Scripts\python.exe .\Question\03_hiring_ahead_of_freight.py
.\.venv\Scripts\python.exe .\Question\04_hardest_to_hire.py
.\.venv\Scripts\python.exe .\Question\05_what_gets_stored.py
.\.venv\Scripts\python.exe .\Question\06_smaller_carriers.py
.\.venv\Scripts\python.exe .\Question\appendix_data_coverage.py
.\.venv\Scripts\python.exe .\Question\appendix_freight_per_payroll.py
```
