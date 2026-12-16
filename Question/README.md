# Analytical Scripts & Executive Charts (`Question/`)

This directory houses the single-source-of-truth Python engine ([`analytics_core.py`](./analytics_core.py)) and 8 focused visual/analytical scripts powered live by **Azure Database for MySQL 8.0** via [`db_conn.py`](./db_conn.py).

Together, they evaluate how **2018–2024 warehousable inter-zone freight** (FAF5.7.1 truck + rail + intermodal, excluding bulk commodities) compares with **2018–2025 logistics hiring and wages** (BLS QCEW + CPI-U) and **DOT FMCSA active motor carriers** across **78** qualifying U.S. metropolitan corridors.

---

## Narrative Flow

```mermaid
flowchart TD
    S01["01_markets_ranked.py<br/><b>Ranked Markets:</b> Top 15 hubs + Top 10/15/20 sensitivity"]
    S02["02_hiring_vs_freight.py<br/><b>Macro Screen:</b> 78-metro scatter against 1:1 parity"]
    S03["03_hiring_ahead_of_freight.py<br/><b>Risk Screen:</b> Log growth dumbbell vs. -26.1 U.S. benchmark"]
    S04["04_hardest_to_hire.py<br/><b>Labor Tightness:</b> Tons/worker & CPI-U real wage pressure"]
    S05["05_what_gets_stored.py<br/><b>Facility Design:</b> Perishable cold-chain, mixed food, secure & dry mix"]
    S06["06_smaller_carriers.py<br/><b>Carrier Market:</b> 2018–2025 NAICS 484 balanced sites vs. jobs + FMCSA owner-ops"]

    S01 --> S02 --> S03 --> S04 --> S05 --> S06
```

---

## Module Catalog

### Shared Engine: `analytics_core.py`
* **`load_warehouse_tables()`** extracts all normalized dimension and fact tables once from MySQL (`fact_faf`, `fact_qcew`, `xwalk_region_county`, `dim_faf_region`, `dim_sctg`, `dim_cpi`, `fact_fmcsa_county`, `dim_county`).
* **`compute_metro_panel(...)`** applies identical balanced-county flags (`is_bal_2024`, `is_bal_2025`), mode & warehousable cargo filters, symmetric log-point growth ($\ln(\text{End}/\text{Start}) \times 100$), annual CPI-U wage deflation, and strict shortlist logic (`Top K` within `Top N` that ALSO beat the `−26.1` log-pt U.S. average). Both all `Question/` scripts and `dashboard_app.py` call this same function.

### Core Story Scripts (`01`–`06`)
1. **`01_markets_ranked.py` -> `01_markets_ranked.png`**  
   Ranks the 15 largest warehousable freight markets by Hiring vs. Freight Gap (`gap_log_pts`) against the `−26.1` U.S. benchmark. Highlights Top-5 Shortlist (**Minneapolis −6.8**, **NY NJ −9.0**, **Boston −9.9**, **Columbus OH −11.7**, **NY NY −13.5**) plus selective #6 **Chicago (−15.5)**, and prints Top 10 / Top 15 / Top 20 sensitivity checks.
2. **`02_hiring_vs_freight.py` -> `02_hiring_vs_freight.png`**  
   Scatter plot across all **78** qualifying metros (`>= 80%` county establishment coverage) with bubble area = 2024 warehousable tons and a `1:1` parity line. Shows `8 of 78` smaller corridors above parity (all 8 had contracting freight where jobs dropped faster).
3. **`03_hiring_ahead_of_freight.py` -> `03_hiring_ahead_of_freight.png`**  
   Horizontal dumbbell plot comparing `2018–2024` freight vs. job log growth across Top-15 metros, distinguishing selective markets above `−26.1` from high-competition hiring surges (`Cleveland −45.7`, `Detroit −45.3`, `Los Angeles −40.7`, `Atlanta −38.4`).
4. **`04_hardest_to_hire.py` -> `04_hardest_to_hire.png`**  
   Pairs `2018` vs `2024` workload intensity (`tons_per_worker`) against CPI-U real pay growth (`dim_cpi` ratio `1.249x`). Confirms Minneapolis, Northern NJ, Boston, and Columbus beat national averages on both load retention and real pay increases.
5. **`05_what_gets_stored.py` -> `05_what_gets_stored.png`**  
   Separates true perishable cold-chain (`SCTG 03, 05`; removing `01 Live animals` to Bulk) from mixed/shelf-stable food (`SCTG 07`), high-value/secure (`08, 09, 21, 35, 38`), and general dry freight.
6. **`06_smaller_carriers.py` -> `06_smaller_carriers.png`**  
   Uses `is_bal_2025 = 1` across `2018–2025` to eliminate suppression shifts: trucking employer establishments rose `+27.7%` vs. `−1.6%` payroll jobs (`11.7 → 9.0` workers/site), alongside **1,174,385** single-truck DOT FMCSA owner-operators (`52.8%` of `2,222,379` active carriers).

### Technical Appendices
- **`appendix_data_coverage.py` -> `appendix_data_coverage.png`**: Audits BLS confidentiality suppression (`19.5%` in NAICS 484, `63.2%` in NAICS 493; stored as `NULL`) and verifies all Top-15 metros keep `96.1%–100.0%` establishment coverage. Note: Connecticut planning-region FIPS realignment in 2024 places CT below `80%` `2018–2024` single-FIPS continuity.
- **`appendix_freight_per_payroll.py` -> `appendix_freight_per_payroll.png`**: Ranks corridors moving the highest warehousable tonnage per logistics payroll dollar (`2024`).

---

## How to Run

From repository root using `.venv`:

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
