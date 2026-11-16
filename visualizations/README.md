# Visualizations and analysis

This folder turns the loaded MySQL tables into analysis and charts. It shows
the full workflow the course asks for:

1. **SQL** pulls and joins the data from the MySQL database.
2. **pandas** cleans, reshapes and analyzes it.
3. **matplotlib / seaborn** draws the charts.

## The project question

> Is freight demand growing faster than the workforce that moves and stores
> it? If so, where?

**Freight demand** is FAF inbound truck tonnage by destination region.
**Workforce** is QCEW private-sector employment and wages in trucking
(NAICS 484) and warehousing (NAICS 493). County data is mapped to FAF regions
through the crosswalk. The study years are **2018–2023**.

Regions where freight is outpacing the workforce may face labor pressure on
carriers, warehouses and CDL training. These results point to places that
are worth investigating. They do not prove a driver shortage.

## Business questions, by script

### `gap_index_analysis.py`: Freight-Labor Gap Index (main analysis)

**Main question:** Among the 15 FAF regions with the most 2023 inbound truck
tonnage, which ones saw freight grow faster than their trucking and
warehousing workforce from 2018 to 2023?

**Gap Index** = tonnage growth % − employment growth %. A value above 0 means
freight grew faster than jobs.

| # | Question | Output |
|---|---|---|
| Q1 | Across all regions, is freight outpacing jobs common or rare? | `gap_index_scatter.png` |
| Q2 | Among the 15 largest regions, which have the highest Gap Index, and how reliable is each score? | `gap_index_bars.png` |
| Q3 | For the top 5 scores, did the gap build steadily or come from one unusual year? | `gap_index_trends.png` |
| Q4 | Does the pandas calculation match the team's `gap_index_query.sql`? | printed check |

| Tool | What it does in this script |
|---|---|
| SQL | Joins the `vw_region_inbound_truck_tons` and `vw_region_labor_annual` views with region names and QCEW suppression counts. Returns 786 rows: 131 regions × 6 years. |
| pandas | Uses `pivot_table` to reshape by year, then calculates growth rates and the Gap Index, ranks regions, flags data-quality risks and prints `describe()` statistics. |
| SQL check | Runs the team's `../gap_index_query.sql` and confirms pandas gets the same top 5. |

**Findings:** In most large regions, jobs grew faster than freight. Only
Remainder of Minnesota (+14.8) and Remainder of Illinois (+6.7) have a
positive Gap Index, and roughly 40% of each region's QCEW rows are
suppressed. Treat both results as leads to check, not conclusions.

### `region_trends.py`: wages, tons and tons per wage dollar

This script recreates the Power BI region-trends page. Its totals match the
Power BI table.

| # | Question | Output |
|---|---|---|
| Q5 | How have trucking and warehousing wages and inbound truck tonnage changed in each region since 2018? | `region_trends.png` (top two charts) |
| Q6 | Which regions handle the most freight per dollar of trucking and warehousing payroll, and how did that change between 2018 and 2023? | `region_trends.png` (bottom chart), `region_trends_summary.csv` |

The top eight regions by 2023 tonnage are colored, and the rest are gray.
The summary CSV adds each region's county count and suppressed-row
percentage. Wages are nominal dollars, so part of any decline in the ratio is
wage inflation.

### `histogram.py`: how freight is distributed across regions

| # | Question | Output |
|---|---|---|
| Q7 | In 2023, is inbound truck tonnage spread evenly across regions, or concentrated in a few large ones? | `inbound_tonnage_histogram.png`, `inbound_tonnage_histogram_summary.csv`, `top_5_inbound_tonnage_regions.csv` |

### `boxplot.py`: how the regional spread changes over time

| # | Question | Output |
|---|---|---|
| Q8 | How does the spread of regional truck tonnage compare across 2018–2023, and when do unusually high or low regions appear? | `inbound_tonnage_boxplot.png`, `inbound_tonnage_boxplot_summary.csv` |

## Supporting files

| File | Purpose |
|---|---|
| `database.py` | Connects to MySQL. `get_data_as_df(table)` reads a whole table; import `engine` to run your own SQL with `pd.read_sql`. |
| `datawrangling.py` | Loads every project table into a dictionary of DataFrames for exploration. |
| `visualizations.py` | Early Streamlit/Plotly dashboard scaffold. Run it with `streamlit run`, not the Play button. |
| `Visualizations.pbix` | Power BI version of the report. |
| `credentials.json` | Database login. **Private: never share or commit it.** |

## How to run

1. Get `credentials.json` from a teammate and put it in this folder.
2. Install the packages (one time only):
   `py -m pip install pandas matplotlib seaborn sqlalchemy pymysql`
3. `gap_index_analysis.py` needs the views from `../gap_index_query.sql` to
   exist in the database. They already do if the Power BI report shows them.
4. From this folder, run a script:

   ```powershell
   py gap_index_analysis.py
   py region_trends.py
   py histogram.py
   py boxplot.py
   ```

   Each script saves its charts and tables in this folder. On this machine,
   `python` is not on the PATH, so use `py`.

## Interpretation limits

- **Suppressed QCEW values are unknown, not zero.** SQL `SUM()` and pandas
  `sum()` skip them, so regional employment and wages are undercounts. Check
  `suppressed_pct` before you rely on a region's numbers.
- **Year-to-year swings in employment** can come from counties moving in and
  out of suppression, not only from real hiring changes.
- **"Remainder of" regions** combine many rural counties. Read their results
  with `../remainder_sensitivity_check.sql` in mind.
- **The Gap Index compares two growth rates.** It does not explain *why* they
  differ.
- **None of these measures show CDL-school capacity or demand.** For that,
  see `../cdl_school_opportunity_query.sql` and its limitations.
