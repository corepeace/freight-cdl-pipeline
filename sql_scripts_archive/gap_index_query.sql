-- =====================================================================
-- STEP 0: Verify industry_code format before running anything below.
-- The memo scopes the project to NAICS 484 (Truck Transportation) and
-- 493 (Warehousing and Storage) at the 3-digit level. Run this first to
-- confirm fact_qcew actually stores codes in that exact form, rather
-- than a more granular subsector code (e.g. '4841', '4931').
-- =====================================================================
SELECT DISTINCT industry_code FROM fact_qcew ORDER BY industry_code;

-- If that returns exactly '484' and '493' (possibly alongside other
-- unrelated codes), the WHERE clauses below are correct as-is. If it
-- instead shows something like '4841', '4842', '4931', etc., adjust
-- the IN (...) lists in the views below to match.


-- =====================================================================
-- VIEW 1: vw_region_labor_annual
-- Total NAICS 484+493 employment per FAF region, per year, summed
-- across every county the crosswalk assigns to that region.
-- =====================================================================
CREATE OR REPLACE VIEW vw_region_labor_annual AS
SELECT
    x.faf_region_id,
    q.year,
    SUM(q.annual_avg_emplvl) AS total_emplvl
FROM fact_qcew q
JOIN xwalk_region_county x ON q.area_fips = x.area_fips
WHERE q.own_code = 5                    -- private sector only (confirmed the only value present)
  AND q.industry_code IN ('484', '493') -- see Step 0 before trusting this
GROUP BY x.faf_region_id, q.year;


-- =====================================================================
-- VIEW 2: vw_region_inbound_truck_tons
-- Total inbound truck tonnage per FAF region, per year, summed across
-- every commodity (sctg2). fact_faf is already filtered to Truck mode
-- and Domestic+Import trade type at load time, so no mode/trade filter
-- is needed here.
-- =====================================================================
CREATE OR REPLACE VIEW vw_region_inbound_truck_tons AS
SELECT
    f.dms_dest AS faf_region_id,
    f.year,
    SUM(f.tons_thousand) AS total_tons_thousand
FROM fact_faf f
WHERE f.is_preliminary = 0   -- excludes 2024; 2018-2023 is the core window
GROUP BY f.dms_dest, f.year;


-- =====================================================================
-- MAIN QUERY: Freight-Labor Gap Index, ranked
-- Gap Index = (2018-2023 inbound truck tonnage growth %)
--           - (2018-2023 NAICS 484+493 employment growth %)
-- Business question: of the 15 FAF regions with the highest 2023
-- inbound tonnage, which 5 have the largest positive Gap Index?
-- =====================================================================
WITH labor_2018 AS (
    SELECT faf_region_id, total_emplvl AS emplvl_2018
    FROM vw_region_labor_annual
    WHERE year = 2018
), labor_2023 AS (
    SELECT faf_region_id, total_emplvl AS emplvl_2023
    FROM vw_region_labor_annual
    WHERE year = 2023
), tons_2018 AS (
    SELECT faf_region_id, total_tons_thousand AS tons_2018
    FROM vw_region_inbound_truck_tons
    WHERE year = 2018
), tons_2023 AS (
    SELECT faf_region_id, total_tons_thousand AS tons_2023
    FROM vw_region_inbound_truck_tons
    WHERE year = 2023
), region_growth AS (
    -- INNER JOINs here mean a region missing data in either year (e.g.
    -- genuinely zero recorded truck flow, per the memo: "missing FAF
    -- combinations mean zero estimated flow") is excluded rather than
    -- treated as a 0. That's intentional -- such a region wouldn't be a
    -- top-15-by-tonnage candidate anyway, and a 0-to-something "growth
    -- rate" is undefined/misleading, not a meaningful data point.
    SELECT
        t23.faf_region_id,
        dr.faf_region_name,
        l18.emplvl_2018,
        l23.emplvl_2023,
        t18.tons_2018,
        t23.tons_2023,
        (l23.emplvl_2023 - l18.emplvl_2018) / l18.emplvl_2018 * 100 AS employment_growth_pct,
        (t23.tons_2023 - t18.tons_2018) / t18.tons_2018 * 100 AS tonnage_growth_pct
    FROM tons_2023 t23
    JOIN tons_2018  t18 ON t23.faf_region_id = t18.faf_region_id
    JOIN labor_2023 l23 ON t23.faf_region_id = l23.faf_region_id
    JOIN labor_2018 l18 ON t23.faf_region_id = l18.faf_region_id
    JOIN dim_faf_region dr ON dr.faf_region_id = t23.faf_region_id
    WHERE l18.emplvl_2018 > 0   -- guards the employment-growth division
      AND t18.tons_2018 > 0     -- guards the tonnage-growth division
), gap_index AS (
    SELECT
        *,
        (tonnage_growth_pct - employment_growth_pct) AS gap_index
    FROM region_growth
), top15_by_tonnage AS (
    SELECT *
    FROM gap_index
    ORDER BY tons_2023 DESC
    LIMIT 15
)
SELECT
    faf_region_id,
    faf_region_name,
    tons_2018,
    tons_2023,
    ROUND(tonnage_growth_pct, 1)   AS tonnage_growth_pct,
    emplvl_2018,
    emplvl_2023,
    ROUND(employment_growth_pct, 1) AS employment_growth_pct,
    ROUND(gap_index, 1)             AS gap_index
FROM top15_by_tonnage
ORDER BY gap_index DESC
LIMIT 5;
