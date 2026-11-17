-- =====================================================================
-- Carrier and warehouse size: establishments and jobs by FAF region,
-- industry and year, 2018-2023
--
-- Question answered:
--   Is trucking splitting into many small carriers while warehousing
--   consolidates into fewer, bigger sites?
--   Average size = jobs / establishments (computed in Python).
--
-- Definitions (BLS QCEW, 3-digit NAICS, private sector only, own_code = 5):
--   484 = Truck Transportation      493 = Warehousing and Storage
--   An establishment is a single worksite with employees, not a company.
--   Owner-operators with no employees are not counted.
--
-- Suppression:
--   When BLS suppresses a county, its establishments, jobs and wages are
--   all NULL, so SUM() omits that county from both numerator and
--   denominator. jobs / establishments therefore compares like with like.
--   suppressed_rows / county_rows shows how much of each region is hidden.
--
-- No row limit: one row per region x industry x year. The Python script
-- builds both the U.S. totals and the regional comparison from it.
-- Run live from Python with pd.read_sql(); no CSV is involved.
-- =====================================================================
SELECT
    x.faf_region_id,
    r.faf_region_name,
    q.industry_code,
    q.year,
    SUM(q.annual_avg_estabs)                             AS establishments,
    SUM(q.annual_avg_emplvl)                             AS employment,
    SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END) AS suppressed_rows,
    COUNT(*)                                             AS county_rows
FROM fact_qcew q
JOIN xwalk_region_county x
    ON x.area_fips = q.area_fips
JOIN dim_faf_region r
    ON r.faf_region_id = x.faf_region_id
WHERE q.own_code = 5
  AND q.industry_code IN ('484', '493')
  AND q.year BETWEEN 2018 AND 2023
GROUP BY x.faf_region_id, r.faf_region_name, q.industry_code, q.year
ORDER BY x.faf_region_id, q.industry_code, q.year;
