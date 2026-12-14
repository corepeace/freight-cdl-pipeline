# Core Analytical Questions and Visualizations (`Question/`)

This directory contains the analytical scripts, data wrangling pipelines, and executive visualizations that answer the primary research and business questions for the ANLY 615 semester project.

Together, these scripts examine how regional freight activity connects with trucking and warehousing employment across the United States between **2018 and 2023**.

---

## The Analytical Storyline

The scripts form a sequential narrative that guides supply chain planners, real estate developers, and workforce investors from broad national trends down to local operational decisions:

```mermaid
flowchart TD
    Q0["best_0_main_top5_shortlist.py<br/><b>Main Shortlist:</b> Which top 15 freight metros have the largest Freight–Labor Gap?"]
    Q1["best_1_where_freight_outruns_labor.py<br/><b>Macro Tension:</b> Scatter of job growth vs. freight growth across all metros (45° line)"]
    Q2["best_2_commodity_facility_type.py<br/><b>Facility Classification:</b> Cold-chain vs. Secure vs. Dry storage requirements"]
    Q3["best_3_labor_tightness.py<br/><b>Labor Pressure:</b> Workload per worker vs. Real CPI-adjusted pay growth"]
    Q4["best_4_regions_to_avoid.py<br/><b>Risk Screen:</b> Dumbbell chart of negative-gap regions and labor oversupply"]
    Q5["question_5_trucking_sites_VS_jobs.py<br/><b>Carrier Splintering:</b> Live SQL analysis of carrier fragmentation (+34% sites vs. +4% jobs)"]
    Q_W["question_tons_to_wages.py<br/><b>Tons-to-Wage Leverage:</b> Ratio of freight tonnage per payroll dollar"]

    Q0 --> Q1 --> Q2 --> Q3 --> Q4 --> Q5 --> Q_W
```

---

## Script Overview & Business Answers

### 1. Data Quality Audit & Diagnostics: `00_data_quality_audit.py`
* **Purpose:** Performs live relational database data quality audits, confidentiality suppression checks, and balanced-panel coverage validation.
* **Key Steps:**
  * Queries `fact_qcew`, `fact_faf`, `xwalk_region_county`, `dim_county`, `dim_faf_region`, `dim_naics`, and `dim_sctg` live from Aiven MySQL via SQLAlchemy (`db_conn.py`).
  * Verifies primary key integrity and confirms zero duplicate rows across all tables.
  * Audits BLS QCEW confidentiality suppression: confirms that suppressed cells (`is_suppressed = TRUE`) are stored as **`NULL`**, never zero.
  * Evaluates linear interpolation rules (max 2 internal missing years) and confirms balanced-panel retention.
  * Measures establishment coverage across the top 15 freight metros (preserving $>80\%$ coverage).
* **Output:** `00_data_quality_audit.png`.

---

### 2. Main Question: `best_0_main_top5_shortlist.py`
* **Business Question:** *Among the 15 largest U.S. freight metros by 2023 inbound truck tons (capturing 47.3% of U.S. metro truck tonnage), which 5 have the highest Freight–Labor Gap Index?*
* **Metric:**
  $$\text{Gap Index} = \Delta \text{Inbound Truck Tons}_{\%} (2018 \rightarrow 2023) - \Delta \text{Logistics Jobs}_{\%} (2018 \rightarrow 2023)$$
  Where logistics jobs include NAICS 484 (Trucking) + NAICS 493 (Warehousing).
* **Cutoff Sensitivity:** Prints a Top 10 (36.7% of metro tons; drops #14 Boston) vs. Top 15 (47.3%, all $\ge 122.7\text{M}$ tons) vs. Top 20 (55.1%; adds #19 Columbus, OH at −6.9) comparison.
* **Visualization:** Ranked horizontal bar chart displaying the Gap Index across the top 15 freight markets. The top 5 opportunity markets are highlighted in green (`#1B7837`), with the national benchmark gap line (−29.8 pts) displayed for comparison.
* **Output:** `best_0_main_top5_shortlist.png`.

---

### 3. Question 1: `best_1_where_freight_outruns_labor.py`
* **Business Question:** *Across all U.S. metropolitan freight regions, where is freight volume growth outpacing the growth of local logistics labor?*
* **Methodology:**
  * Computes 2018–2023 percentage growth in inbound truck tonnage ($y$-axis) and logistics employment ($x$-axis) for every metropolitan FAF zone with $\ge 80\%$ establishment coverage.
  * Plots a **45-degree dashed parity line** ($y = x$) plus `0%` growth crosshairs so positive-freight growth hubs are clearly separated from contracting-freight hubs where jobs simply fell faster.
  * Aligns bubble colors with the project's decision tiers: **Green** = Top-5 Shortlist, **Red** = Top-15 below national benchmark (oversupply risk), **Blue** = small/specialized above-parity hubs (non-Top-15 scale), **Gray** = other U.S. metros. Bubble area encodes 2023 inbound truck tonnage.
* **Interpretation:** None of the Top-15 major metros sit above parity; the Top-5 green hubs sit closest to parity, while the 9 blue hubs above parity are smaller corridors (6 of which had negative freight growth).
* **Output:** `best_1_where_freight_outruns_labor.png`.

---

### 4. Question 2: `best_2_commodity_facility_type.py`
* **Business Question:** *Which commodity groups drive demand in the top freight regions, and what specific storage facilities (Cold-Chain, High-Value Secure, or General Dry) do they require?*
* **Methodology:**
  * Filters out non-warehousable bulk commodities (e.g., gravel, natural sands, crude petroleum, coal).
  * Groups inbound SCTG2 commodities into three operational facility types:
    * **Cold-Chain:** Perishable agricultural products, meat, seafood, dairy, and foodstuffs requiring temperature-controlled refrigeration.
    * **High-Value / Secure:** Precision electronics, pharmaceuticals, and high-value manufactured equipment requiring high security and climate control.
    * **General Dry Storage:** Standard consumer packaged goods, textiles, plastics, furniture, and paper.
* **Visualization:** 100% stacked horizontal bar chart for the top 15 freight metros, ordered by shortlist rank.
* **Output:** `best_2_commodity_facility_type.png`.

---

### 5. Question 3: `best_3_labor_tightness.py`
* **Business Question:** *Where is the logistics labor market structurally tightest—and were low-growth shortlist markets tight rather than already oversupplied in 2018?*
* **Methodology:**
  * Reports both 2018 baseline and 2023 workload levels (`tons_per_worker_2018`, `tons_per_worker_2023`) alongside two growth pressure signals:
    1. **Workload Strain ($x$-axis):** Percentage change in inbound truck tons per logistics worker ($\Delta \text{Tons / Worker}$).
    2. **Wage Pressure ($y$-axis):** Real, inflation-adjusted percentage growth in average annual pay, deflated using the BLS Consumer Price Index (CPI-U: 251.107 in 2018 $\rightarrow$ 304.702 in 2023).
  * Uses green (`#1B7837`) for Top-5 shortlist markets (avoiding red so tight labor is never confused with "avoid") and slate (`#475569`) for loose markets.
* **Interpretation:** The **top-right quadrant** identifies markets where workers are handling heavier freight loads while employers are simultaneously bidding up real wages—confirming true structural tightness rather than pre-existing 2018 slack.
* **Output:** `best_3_labor_tightness.png`.

---

### 6. Question 4: `best_4_regions_to_avoid.py`
* **Business Question:** *Which freight regions display a negative gap and represent potential investment risks or labor oversupply?*
* **Methodology:**
  * Because national freight volume dropped slightly over this period while logistics hiring expanded, all top 15 metros had negative Gap Index values.
  * Classifies markets against the U.S. national gap benchmark using the unified color standard:
    * **Avoid / Short-Term Only (Red):** Regions with a gap worse than the national benchmark (freight contracted or stayed flat while jobs surged).
    * **Selective Entry (Green):** Regions with a negative gap that still outperformed the national benchmark.
* **Visualization:** Dumbbell plot showing 2018–2023 freight growth vs. job growth for each metro, sorted by gap severity.
* **Output:** `best_4_regions_to_avoid.png`.

---

### 7. Question 5: `question_5_trucking_sites_VS_jobs.py`
* **Business Question:** *Is the trucking industry atomizing into smaller, fragmented carriers?*
* **Methodology (Live MySQL Query):**
  * Connects live via SQLAlchemy with TLS encryption to Aiven MySQL.
  * Executes [`carrier_size_query.sql`](../carrier_size_query.sql) to retrieve annual establishment and employment counts for private trucking (NAICS 484).
  * Computes average site size:
    $$\text{Average Site Size} = \frac{\sum \text{Employment}}{\sum \text{Establishments}}$$
  * Normalizes both series to an index ($2018 = 100$).
* **Key Finding:** Between 2018 and 2023, U.S. trucking employer establishments surged **+34%** while payroll jobs grew only **+4%**. Average carrier size shrank from **11.5 to 8.9 workers**.
* **Strategic Relevance:** Micro-fleets and small carriers cannot afford in-house driver training academies; they rely entirely on external vocational CDL schools.
* **Output:** `question_5_trucking_sites_VS_jobs.png`.

---

## How to Run the Scripts

From the repository root in PowerShell:

```powershell
# 1. Install dependencies
python -m pip install pandas numpy matplotlib seaborn sqlalchemy pymysql openpyxl

# 2. Run the Step 0 data quality audit or any question script
python .\Question\00_data_quality_audit.py
python .\Question\best_0_main_top5_shortlist.py
python .\Question\best_1_where_freight_outruns_labor.py
python .\Question\best_2_commodity_facility_type.py
python .\Question\best_3_labor_tightness.py
python .\Question\best_4_regions_to_avoid.py
python .\Question\question_5_trucking_sites_VS_jobs.py
python .\Question\question_tons_to_wages.py
```

> [!IMPORTANT]
> **Live Relational Database Requirement:** Per course policy, every question script programmatically connects to the cloud MySQL database (Azure / Aiven) via SQLAlchemy (`db_conn.py`) and queries tables directly via `pd.read_sql()`. Manual or static CSV exports are eliminated. Database credentials must be present in `CrossWalk/db_config.env` (or `CrossWalk/aiven_config.env`) or the `DATABASE_URL` environment variable.

---

## Methodological Boundaries & Limitations

* **Screening vs. Causality:** These models identify macro demand indicators and market tightness. They do not prove causality, nor do they account for local zoning regulations, land costs, or micro-level highway congestion.
* **Data Suppression:** Small counties with few carriers are suppressed by BLS to protect business confidentiality. Suppressed values are treated as `NULL` and omitted from totals; they are never assumed to be zero.
* **Owner-Operators:** QCEW covers employer establishments subject to state unemployment insurance. Independent owner-operators without payroll employees are not captured; true carrier fragmentation is therefore even higher than reported in Question 5.
