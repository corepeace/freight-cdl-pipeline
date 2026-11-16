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

## Course PDFs connected to the project

| PDF reading | Main lesson | Where it connects in this project |
|---|---|---|
| Week 1 PDF: Your Data Toolkit and First Steps in Python | Python basics, course tools, and working with an AI co-pilot. | A starting point for reading every Python script. Use the co-pilot to explain code, then check that you understand and test it. |
| Week 2 PDF: Teaching Your Code to Make Decisions | Booleans, comparisons, and `if`/`elif`/`else`. | Understand filters such as keeping selected years, industries, and non-preliminary FAF rows. |
| Week 3 PDF: Loops and Functions | Reusable functions and avoiding repeated code. | Follow `main()` and helper functions in the cleaners, loaders, and chart scripts. The boxplot's plotting function keeps chart code separate from data preparation. |
| Week 4 PDF: Lists, Dictionaries, and JSON | Organizing collections and nested data. | Helps with metadata and configuration structures; for example, the visualization database helper reads its connection settings from JSON. |
| Week 5 PDF: Introduction to SQL | Relational databases and basic `SELECT`, `FROM`, and `WHERE` queries. | Understand how project code selects data and filters database rows. |
| Week 6 PDF: SQL Joins and Aggregations | `JOIN`, `GROUP BY`, aggregate functions, and `HAVING`. | Apply these ideas to the county-to-region relationship and the SQL analysis views and queries. |
| Week 9 PDF: Pandas Series, DataFrames, and Filtering | Loading tabular data and filtering it with Pandas. | Follow the source cleaners and chart scripts as they select rows and work with DataFrames. |
| Week 10 PDF: The Art of Cleaning Data | Missing values, duplicates, and data types. | Connect to QCEW suppression handling, source-data validation, and the cleaning steps in both data pipelines. |
| Week 11 PDF: Transforming and Merging Data in Pandas | Transformations, `apply`, and DataFrame joins. | Understand the Pandas merges used to build the crosswalk and enrich data. Check keys and row counts after a merge. |
| Week 12 PDF: Visualizing Quality and Messy Realities | Database/API integration, diagnostic tables, histograms, boxplots, and refactoring. | This is the closest PDF match for the chart scripts and for tracing data from a database into a DataFrame and visualization. |

## Professor scripts to compare with

These are practice examples. They use different datasets and, in some cases,
a different database system; learn the technique rather than copying their
data columns or credentials.

| Professor example | What to notice | Project connection |
|---|---|---|
| [Homework 5 SQL](https://github.com/corepeace/Anly615-class-homework-scripts/blob/main/Session%205/homework_5.sql) | Selecting columns, filtering with `WHERE`, sorting, and limiting results. | A starting example for reading and filtering relational data. |
| [Homework 6 SQL](https://github.com/corepeace/Anly615-class-homework-scripts/blob/main/Session%206/homework_6.sql) | Aggregations, `GROUP BY`, joins, and summaries. | Similar query building blocks appear in the project's region/year analyses. |
| [Homework 9: E-Commerce Transaction Sanitization](https://github.com/corepeace/Anly615-class-homework-scripts/blob/main/Session%2010/hw_09_clean_ecommerce.py) | Small functions that audit missing/duplicate rows, coerce types, clean values, and return results. | Compare its cleaning structure with the FAF and QCEW preparation scripts. Its e-commerce rules are not rules for FAF or QCEW. |
| [Homework 10: Logistics Network Route Profiling](https://github.com/corepeace/Anly615-class-homework-scripts/blob/main/Session%2011/hw_10_logistics_enrichment.py) | Reads SQL results into Pandas, merges metadata, and transforms rows. | Compare the database-to-DataFrame and merge steps with the project. This homework uses local SQLite; the project uses MySQL/Aiven. |
| [Homework 11: UFO Forensics](https://github.com/corepeace/Anly615-class-homework-scripts/blob/main/Session%2012/HW/hw_11_ufo_forensics.py) | The histogram uses Pandas/Matplotlib; the boxplot uses Seaborn with a white-grid theme, `Set2`, labels, and saved output. | This is the direct plotting-style reference for the two standalone freight charts. The UFO data and business question are not used in the project. |
| [Week 12 table and charts demo](https://github.com/corepeace/Anly615-class-homework-scripts/blob/main/Session%2012/Table%20and%20Charts%20Demo/demo.py) | Builds Pandas audit/summarization tables and uses histograms and boxplots to investigate data quality. | Compare the diagnostic purpose of the project histogram and boxplot. |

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
