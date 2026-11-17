-- =====================================================================
-- Trucking vs warehousing job growth, by FAF region, 2018 -> 2023
--
-- Question answered:
--   In each FAF region, did warehousing jobs grow faster than trucking
--   jobs? In other words, is logistics hiring shifting from drivers to
--   warehouses?
--
--   split_pct = warehousing_growth_pct - trucking_growth_pct
--     > 0  warehousing jobs grew faster than trucking jobs
--     < 0  trucking jobs grew faster than warehousing jobs
--   The output is ordered by split_pct, largest first.
--
-- Definitions (BLS QCEW, 3-digit NAICS):
--   484 = Truck Transportation (carriers employing drivers)
--   493 = Warehousing and Storage
--
-- Filters:
--   * own_code = 5: private sector only
--   * years 2018 and 2023 only (start and end of the study window)
--   * fact_faf: final data only (is_preliminary = FALSE), used only to
--     rank regions by 2023 inbound truck tonnage
--
-- No row limit: the query returns every eligible region, so the Python
-- script chooses how many to show. tonnage_rank ranks regions by 2023
-- inbound truck tons, so the script can filter with
--   df[df["tonnage_rank"] <= 15]   (or 25, etc.)
--
-- tonnage_rank uses the same pool as gap_index_query.sql: regions with
-- inbound truck tons in 2018 (> 0) and 2023, and combined 484 + 493
-- employment in 2018 (> 0) and 2023. tonnage_rank <= 15 is therefore the
-- same top 15 as the Gap Index chart. A region also needs 484 and 493
-- employment in both years (with 2018 > 0) to get a growth rate; if it
-- fails that check, its row is omitted, which leaves a gap in the ranks
-- rather than renumbering the other regions.
--
-- Suppression:
--   BLS-suppressed QCEW values are stored as NULL. SUM() omits them; they
--   are NOT treated as zero. Regional totals are therefore undercounts
--   where counties are suppressed, and growth rates can shift if a county
--   is suppressed in one year but not the other. suppressed_pct_484 and
--   suppressed_pct_493 give the share of the region's county rows that
--   were suppressed (worse of 2018 and 2023), so the Python script can
--   keep only regions with reliable data.
--
-- Run live from Python with pd.read_sql(); no CSV is involved.
-- =====================================================================
WITH labor_by_industry AS (
    -- Employment per region, industry and year.
    SELECT
        x.faf_region_id,
        q.industry_code,
        q.year,
        SUM(q.annual_avg_emplvl) AS employment,
        100.0 * SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END)
            / COUNT(*) AS suppressed_pct
    FROM fact_qcew q
    JOIN xwalk_region_county x
        ON x.area_fips = q.area_fips
    WHERE q.own_code = 5
      AND q.industry_code IN ('484', '493')
      AND q.year IN (2018, 2023)
    GROUP BY x.faf_region_id, q.industry_code, q.year
),
labor_wide AS (
    -- One row per region: each industry's 2018 and 2023 employment.
    SELECT
        faf_region_id,
        MAX(CASE WHEN industry_code = '484' AND year = 2018 THEN employment END) AS employment_484_2018,
        MAX(CASE WHEN industry_code = '484' AND year = 2023 THEN employment END) AS employment_484_2023,
        MAX(CASE WHEN industry_code = '493' AND year = 2018 THEN employment END) AS employment_493_2018,
        MAX(CASE WHEN industry_code = '493' AND year = 2023 THEN employment END) AS employment_493_2023,
        -- Worse of the two years: share of county rows BLS suppressed.
        MAX(CASE WHEN industry_code = '484' THEN suppressed_pct END) AS suppressed_pct_484,
        MAX(CASE WHEN industry_code = '493' THEN suppressed_pct END) AS suppressed_pct_493
    FROM labor_by_industry
    GROUP BY faf_region_id
),
labor_combined AS (
    -- Combined 484 + 493 employment, used only for the top-15 eligibility
    -- check (mirrors vw_region_labor_annual in gap_index_query.sql).
    SELECT
        faf_region_id,
        SUM(CASE WHEN year = 2018 THEN employment END) AS logistics_2018,
        SUM(CASE WHEN year = 2023 THEN employment END) AS logistics_2023
    FROM labor_by_industry
    GROUP BY faf_region_id
),
tons AS (
    SELECT
        dms_dest AS faf_region_id,
        SUM(CASE WHEN year = 2018 THEN tons_thousand END) AS tons_2018,
        SUM(CASE WHEN year = 2023 THEN tons_thousand END) AS tons_2023
    FROM fact_faf
    WHERE is_preliminary = FALSE
      AND year IN (2018, 2023)
    GROUP BY dms_dest
),
ranked_by_tonnage AS (
    SELECT
        t.faf_region_id,
        t.tons_2023,
        RANK() OVER (ORDER BY t.tons_2023 DESC) AS tonnage_rank
    FROM tons t
    JOIN labor_combined c
        ON c.faf_region_id = t.faf_region_id
    WHERE t.tons_2018 > 0
      AND t.tons_2023 IS NOT NULL
      AND c.logistics_2018 > 0
      AND c.logistics_2023 IS NOT NULL
),
growth AS (
    SELECT
        top.faf_region_id,
        r.faf_region_name,
        w.employment_484_2018,
        w.employment_484_2023,
        100.0 * (w.employment_484_2023 - w.employment_484_2018)
            / w.employment_484_2018 AS trucking_growth_pct,
        w.employment_493_2018,
        w.employment_493_2023,
        100.0 * (w.employment_493_2023 - w.employment_493_2018)
            / w.employment_493_2018 AS warehousing_growth_pct,
        top.tons_2023,
        top.tonnage_rank,
        w.suppressed_pct_484,
        w.suppressed_pct_493
    FROM ranked_by_tonnage top
    JOIN labor_wide w
        ON w.faf_region_id = top.faf_region_id
    JOIN dim_faf_region r
        ON r.faf_region_id = top.faf_region_id
    WHERE w.employment_484_2018 > 0          -- both industries present in
      AND w.employment_493_2018 > 0          -- both years, with a non-zero
      AND w.employment_484_2023 IS NOT NULL  -- 2018 base for the growth
      AND w.employment_493_2023 IS NOT NULL  -- rate
)
SELECT
    faf_region_id,
    faf_region_name,
    employment_484_2018,
    employment_484_2023,
    ROUND(trucking_growth_pct, 1)                          AS trucking_growth_pct,
    employment_493_2018,
    employment_493_2023,
    ROUND(warehousing_growth_pct, 1)                       AS warehousing_growth_pct,
    ROUND(warehousing_growth_pct - trucking_growth_pct, 1) AS split_pct,
    ROUND(tons_2023, 1)                                    AS tons_2023,
    employment_484_2023 + employment_493_2023              AS logistics_jobs_2023,
    tonnage_rank,
    ROUND(suppressed_pct_484, 1)                           AS suppressed_pct_484,
    ROUND(suppressed_pct_493, 1)                           AS suppressed_pct_493
FROM growth
ORDER BY split_pct DESC;
