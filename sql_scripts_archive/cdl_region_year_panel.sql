-- =====================================================================
-- CDL market panel: one row per FAF region per year, 2018-2023
--
-- Feeds Question/best_6_cdl_market_quadrant.py and Question/cdl_dashboard.py.
-- Both run this file live with pd.read_sql(); no CSV is involved.
--
-- Returns 131 regions x 6 years. Each row has:
--   * trucking (NAICS 484, private) jobs, establishments, and wages,
--     summed over the region's counties through xwalk_region_county
--   * suppressed and total QCEW county rows, to judge reliability
--   * inbound truck tonnage and value (FAF, final years only)
--
-- Growth rates, jobs added, pay, tons per job, and the opportunity score
-- are computed in pandas, so the dashboard filters and weights can change
-- without re-querying the database.
--
-- Limitations:
--   * QCEW suppressed values are NULL. SUM() skips them, so jobs and wages
--     are undercounts where suppressed_rows > 0. Wages and jobs are
--     usually suppressed together, so pay per job is less affected.
--   * Warehousing (NAICS 493) is excluded: CDL demand is about drivers.
--   * FAF tonnage is inbound truck freight to the destination region.
--   * There is no CDL-school, capacity, enrolment, or tuition data here.
-- =====================================================================
WITH labor AS (
    SELECT
        x.faf_region_id,
        q.year,
        SUM(q.annual_avg_emplvl) AS truck_jobs,
        SUM(q.annual_avg_estabs) AS truck_estabs,
        SUM(q.total_annual_wages) AS truck_wages,
        SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END) AS suppressed_rows,
        COUNT(*) AS qcew_rows
    FROM fact_qcew q
    JOIN xwalk_region_county x
        ON x.area_fips = q.area_fips
    WHERE q.own_code = 5
      AND q.industry_code = '484'
      AND q.year BETWEEN 2018 AND 2023
    GROUP BY x.faf_region_id, q.year
),
freight AS (
    SELECT
        dms_dest AS faf_region_id,
        year,
        SUM(tons_thousand) AS tons_thousand,
        SUM(value_million) AS value_million
    FROM fact_faf
    WHERE is_preliminary = FALSE
      AND year BETWEEN 2018 AND 2023
    GROUP BY dms_dest, year
)
SELECT
    r.faf_region_id,
    r.faf_region_name,
    l.year,
    l.truck_jobs,
    l.truck_estabs,
    l.truck_wages,
    l.suppressed_rows,
    l.qcew_rows,
    f.tons_thousand,
    f.value_million
FROM labor l
JOIN freight f
    ON f.faf_region_id = l.faf_region_id
   AND f.year = l.year
JOIN dim_faf_region r
    ON r.faf_region_id = l.faf_region_id
ORDER BY r.faf_region_id, l.year;
