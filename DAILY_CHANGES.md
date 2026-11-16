# Daily Changes

This file records notable changes to the project by date. Dates use the
project's local time (Central Time).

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
