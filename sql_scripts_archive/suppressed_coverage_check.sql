-- =====================================================================
-- Suppressed / missing QCEW coverage, by FAF region
-- Module 10 (selection bias): QCEW suppresses confidential cells more
-- often for small counties. Since regions are selected and ranked by
-- inbound tonnage, a region with heavy suppression could have a less
-- reliable employment-growth figure feeding its Gap Index. This surfaces
-- which regions are most exposed, so the team can decide whether to flag,
-- exclude, or caveat them rather than treat every region's Gap Index as
-- equally trustworthy.
-- =====================================================================
SELECT
    x.faf_region_id,
    dr.faf_region_name,
    COUNT(*) AS total_county_industry_year_rows,
    SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END) AS suppressed_rows,
    ROUND(100.0 * SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END) / COUNT(*), 1) AS suppressed_pct
FROM fact_qcew q
JOIN xwalk_region_county x ON q.area_fips = x.area_fips
JOIN dim_faf_region dr ON dr.faf_region_id = x.faf_region_id
WHERE q.own_code = 5
  AND q.industry_code IN ('484', '493')
  AND q.year BETWEEN 2018 AND 2023
GROUP BY x.faf_region_id, dr.faf_region_name
ORDER BY suppressed_pct DESC
LIMIT 20;
