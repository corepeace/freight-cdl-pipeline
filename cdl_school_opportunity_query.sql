-- =====================================================================
-- Potential CDL training-market screening, by FAF region
--
-- Ranks regions using four indicators:
--   1. 2023 trucking employment (NAICS 484)
--   2. 2018-2023 trucking employment growth
--   3. 2023 inbound truck tonnage
--   4. 2018-2023 inbound truck-tonnage growth
--
-- Each indicator is converted to a percentile rank, then the four
-- percentiles are averaged equally. A higher score means a region ranks
-- relatively high on these demand-related indicators. This is a screening
-- score, not a validated measure of CDL-school viability.
--
-- Important limitations:
--   * This query has no CDL-school location, capacity, enrollment, or
--     completion data, so it cannot identify underserved areas or prove
--     that a new school would be viable.
--   * QCEW suppressed values are NULL. SUM() omits those values, so
--     employment totals may be incomplete; suppression counts are included
--     to help flag regions that need review.
--   * Only regions with positive 2018 employment and tonnage and data in
--     both selected years are ranked. The output is limited to 15 regions.
--   * Run against the current fact_faf schema created by
--     FAF_BTS/fix_faf_schema.sql.
-- =====================================================================
WITH labor_by_region_year AS (
    SELECT
        x.faf_region_id,
        q.year,
        SUM(q.annual_avg_emplvl) AS truck_employment,
        SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END) AS suppressed_rows,
        COUNT(*) AS qcew_rows
    FROM fact_qcew q
    JOIN xwalk_region_county x
        ON x.area_fips = q.area_fips
    WHERE q.own_code = 5
      AND q.industry_code = '484'
      AND q.year IN (2018, 2023)
    GROUP BY x.faf_region_id, q.year
),
labor AS (
    SELECT
        faf_region_id,
        MAX(CASE WHEN year = 2018 THEN truck_employment END) AS employment_2018,
        MAX(CASE WHEN year = 2023 THEN truck_employment END) AS employment_2023,
        MAX(CASE WHEN year = 2018 THEN suppressed_rows END) AS suppressed_2018,
        MAX(CASE WHEN year = 2023 THEN suppressed_rows END) AS suppressed_2023,
        MAX(CASE WHEN year = 2018 THEN qcew_rows END) AS qcew_rows_2018,
        MAX(CASE WHEN year = 2023 THEN qcew_rows END) AS qcew_rows_2023
    FROM labor_by_region_year
    GROUP BY faf_region_id
),
freight_by_region_year AS (
    SELECT
        dms_dest AS faf_region_id,
        year,
        SUM(tons_thousand) AS truck_tons_thousand
    FROM fact_faf
    WHERE year IN (2018, 2023)
      AND is_preliminary = FALSE
    GROUP BY dms_dest, year
),
freight AS (
    SELECT
        faf_region_id,
        MAX(CASE WHEN year = 2018 THEN truck_tons_thousand END) AS tons_2018,
        MAX(CASE WHEN year = 2023 THEN truck_tons_thousand END) AS tons_2023
    FROM freight_by_region_year
    GROUP BY faf_region_id
),
metrics AS (
    SELECT
        l.faf_region_id,
        r.faf_region_name,
        l.employment_2018,
        l.employment_2023,
        100.0 * (l.employment_2023 - l.employment_2018)
            / NULLIF(l.employment_2018, 0) AS employment_growth_pct,
        f.tons_2018,
        f.tons_2023,
        100.0 * (f.tons_2023 - f.tons_2018)
            / NULLIF(f.tons_2018, 0) AS freight_growth_pct,
        l.suppressed_2018,
        l.suppressed_2023,
        l.qcew_rows_2018,
        l.qcew_rows_2023
    FROM labor l
    JOIN freight f
        ON f.faf_region_id = l.faf_region_id
    JOIN dim_faf_region r
        ON r.faf_region_id = l.faf_region_id
    WHERE l.employment_2018 > 0
      AND f.tons_2018 > 0
),
ranked AS (
    SELECT
        *,
        100.0 * (
            PERCENT_RANK() OVER (ORDER BY employment_2023) +
            PERCENT_RANK() OVER (ORDER BY employment_growth_pct) +
            PERCENT_RANK() OVER (ORDER BY tons_2023) +
            PERCENT_RANK() OVER (ORDER BY freight_growth_pct)
        ) / 4 AS opportunity_score
    FROM metrics
)
SELECT
    faf_region_id,
    faf_region_name,
    ROUND(opportunity_score, 1) AS opportunity_score,
    employment_2023,
    ROUND(employment_growth_pct, 1) AS employment_growth_pct,
    ROUND(tons_2023, 1) AS truck_tons_thousand_2023,
    ROUND(freight_growth_pct, 1) AS freight_growth_pct,
    suppressed_2018,
    suppressed_2023,
    qcew_rows_2018,
    qcew_rows_2023
FROM ranked
ORDER BY opportunity_score DESC, faf_region_id ASC
LIMIT 15;
