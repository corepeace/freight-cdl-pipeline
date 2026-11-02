-- =====================================================================
-- Remainder-of-State sensitivity check
-- Re-runs the Gap Index ranking excluding any FAF region whose name
-- starts with "Remainder of" -- these broad statewide catch-all regions
-- dominated the first run's top-5 by land-area-driven tonnage volume,
-- not by meaningful metro-level freight activity. Reuses the two views
-- built by gap_index_query.sql (vw_region_labor_annual,
-- vw_region_inbound_truck_tons) -- run that script first if they don't
-- exist yet.
--
-- Caveat: a few single-CFS-area states (e.g. Iowa, Alaska, Rhode Island)
-- are whole-state regions without a "Remainder of" prefix in their name,
-- so this filter catches most but not all non-metro-specific regions.
-- Whether to exclude those too is a team judgment call, not a data fact.
-- =====================================================================
WITH labor_2018 AS (
    SELECT faf_region_id, total_emplvl AS emplvl_2018
    FROM vw_region_labor_annual WHERE year = 2018
),
labor_2023 AS (
    SELECT faf_region_id, total_emplvl AS emplvl_2023
    FROM vw_region_labor_annual WHERE year = 2023
),
tons_2018 AS (
    SELECT faf_region_id, total_tons_thousand AS tons_2018
    FROM vw_region_inbound_truck_tons WHERE year = 2018
),
tons_2023 AS (
    SELECT faf_region_id, total_tons_thousand AS tons_2023
    FROM vw_region_inbound_truck_tons WHERE year = 2023
),
region_growth AS (
    SELECT
        t23.faf_region_id,
        dr.faf_region_name,
        l18.emplvl_2018, l23.emplvl_2023,
        t18.tons_2018, t23.tons_2023,
        (l23.emplvl_2023 - l18.emplvl_2018) / l18.emplvl_2018 * 100 AS employment_growth_pct,
        (t23.tons_2023 - t18.tons_2018) / t18.tons_2018 * 100 AS tonnage_growth_pct
    FROM tons_2023 t23
    JOIN tons_2018  t18 ON t23.faf_region_id = t18.faf_region_id
    JOIN labor_2023 l23 ON t23.faf_region_id = l23.faf_region_id
    JOIN labor_2018 l18 ON t23.faf_region_id = l18.faf_region_id
    JOIN dim_faf_region dr ON dr.faf_region_id = t23.faf_region_id
    WHERE l18.emplvl_2018 > 0
      AND t18.tons_2018 > 0
      AND dr.faf_region_name NOT LIKE 'Remainder of%'   -- the only change vs. the main query
),
gap_index AS (
    SELECT *, (tonnage_growth_pct - employment_growth_pct) AS gap_index
    FROM region_growth
),
top15_named AS (
    SELECT * FROM gap_index ORDER BY tons_2023 DESC LIMIT 15
)
SELECT
    faf_region_id, faf_region_name,
    tons_2018, tons_2023, ROUND(tonnage_growth_pct, 1) AS tonnage_growth_pct,
    emplvl_2018, emplvl_2023, ROUND(employment_growth_pct, 1) AS employment_growth_pct,
    ROUND(gap_index, 1) AS gap_index
FROM top15_named
ORDER BY gap_index DESC
LIMIT 5;
