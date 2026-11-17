-- =====================================================================
-- Trucking vs warehousing jobs, U.S. total by year, 2018-2023
--
-- Question answered:
--   Are trucking and warehousing jobs moving apart over time?
--   One row per industry per year, summed over every county mapped to a
--   FAF region (the same counties trucking_vs_warehousing_query.sql uses).
--
-- Definitions (BLS QCEW, 3-digit NAICS, private sector only, own_code = 5):
--   484 = Truck Transportation      493 = Warehousing and Storage
--
-- Suppression:
--   BLS-suppressed values are NULL and SUM() omits them, so these totals
--   cover published counties only. suppressed_rows / county_rows lets the
--   script check that the suppressed share is steady across years, which
--   is what makes the year-to-year trend comparable.
--
-- Run live from Python with pd.read_sql(); no CSV is involved.
-- =====================================================================
SELECT
    q.industry_code,
    q.year,
    SUM(q.annual_avg_emplvl)                              AS employment,
    SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END) AS suppressed_rows,
    COUNT(*)                                             AS county_rows
FROM fact_qcew q
JOIN xwalk_region_county x
    ON x.area_fips = q.area_fips
WHERE q.own_code = 5
  AND q.industry_code IN ('484', '493')
  AND q.year BETWEEN 2018 AND 2023
GROUP BY q.industry_code, q.year
ORDER BY q.industry_code, q.year;
