-- =====================================================================
-- Question 0 & Question 4: Regional Freight–Labor Gap Index Panel
--
-- Joins inbound truck freight (fact_faf) with logistics employment
-- (private sector NAICS 484 trucking + NAICS 493 warehousing from fact_qcew)
-- via the geographic bridge table xwalk_region_county.
--
-- Filters:
--   * own_code = 5 (private sector)
--   * industry_code IN ('484', '493')
--   * years 2018 and 2023 (study window endpoints)
--   * is_preliminary = FALSE (final FAF freight data)
-- =====================================================================
WITH labor AS (
    SELECT
        x.faf_region_id,
        q.year,
        SUM(q.annual_avg_emplvl)                              AS emp_total,
        SUM(q.annual_avg_estabs)                              AS estabs_total,
        SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END) AS suppressed_rows,
        COUNT(*)                                              AS county_rows
    FROM fact_qcew q
    JOIN xwalk_region_county x ON q.area_fips = x.area_fips
    WHERE q.own_code = 5
      AND q.industry_code IN ('484', '493')
      AND q.year IN (2018, 2023)
    GROUP BY x.faf_region_id, q.year
),
freight AS (
    SELECT
        dms_dest AS faf_region_id,
        year,
        SUM(tons_thousand) AS tons_k
    FROM fact_faf
    WHERE is_preliminary = FALSE
      AND year IN (2018, 2023)
    GROUP BY dms_dest, year
)
SELECT
    r.faf_region_id                                          AS faf_zone,
    r.faf_region_name,
    r.faf_region_name_short,
    f.year,
    f.tons_k,
    l.emp_total,
    l.estabs_total,
    l.suppressed_rows,
    l.county_rows,
    CASE 
        WHEN r.faf_region_name LIKE '%CFS Area%' 
         AND r.faf_region_name NOT LIKE 'Remainder of%' THEN 1 
        ELSE 0 
    END AS is_metro
FROM freight f
JOIN labor l 
    ON f.faf_region_id = l.faf_region_id 
   AND f.year = l.year
JOIN dim_faf_region r 
    ON r.faf_region_id = f.faf_region_id
ORDER BY f.faf_region_id, f.year;
