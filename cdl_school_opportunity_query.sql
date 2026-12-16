-- =====================================================================
-- CDL Driver Demand vs. Training Supply Screen, by FAF Region (2024)
--
-- Fixes the previous demand-only ranking by pairing:
--   DEMAND & TIGHTNESS:
--     1. FMCSA active drivers & single-truck owner-operators (fact_fmcsa_county)
--     2. New carrier formations (2023 -> 2024) & truck driver real wage growth
--     3. Warehousable inter-zone freight growth (2018 -> 2024)
--   TRAINING SUPPLY:
--     4. Technical & trade schools (QCEW NAICS 611519, includes CDL) per
--        1,000 FMCSA drivers — separating large markets from genuinely
--        underserved training corridors.
-- =====================================================================
WITH trucking_qcew AS (
    SELECT
        x.faf_region_id,
        q.year,
        SUM(q.emp_bal_2024)   AS truck_emp,
        SUM(q.wages_bal_2024) AS truck_wages
    FROM fact_qcew q
    JOIN xwalk_region_county x ON x.area_fips = q.area_fips
    WHERE q.own_code = 5
      AND q.industry_code = '484'
      AND q.is_bal_2024 = 1
      AND q.year IN (2018, 2024)
    GROUP BY x.faf_region_id, q.year
),
schools_2024 AS (
    SELECT
        x.faf_region_id,
        SUM(COALESCE(q.annual_avg_estabs, 0)) AS trade_school_sites,
        SUM(COALESCE(q.annual_avg_emplvl, 0)) AS trade_school_jobs
    FROM fact_qcew q
    JOIN xwalk_region_county x ON x.area_fips = q.area_fips
    WHERE q.own_code = 5
      AND q.industry_code = '611519'
      AND q.year = 2024
    GROUP BY x.faf_region_id
),
fmcsa_region AS (
    SELECT
        x.faf_region_id,
        SUM(m.forhire_carriers)  AS forhire_carriers,
        SUM(m.owner_op_carriers) AS owner_op_carriers,
        SUM(m.fmcsa_drivers)     AS fmcsa_drivers,
        SUM(m.fmcsa_cdl_drivers) AS fmcsa_cdl_drivers,
        SUM(m.new_carriers_2024) AS new_carriers_2024
    FROM fact_fmcsa_county m
    JOIN xwalk_region_county x ON x.area_fips = m.area_fips
    GROUP BY x.faf_region_id
),
freight_region AS (
    SELECT
        f.dms_dest AS faf_region_id,
        MAX(CASE WHEN f.year = 2018 THEN tons END) AS tons_2018,
        MAX(CASE WHEN f.year = 2024 THEN tons END) AS tons_2024
    FROM (
        SELECT f.dms_dest, f.year, SUM(f.tons_thousand) AS tons
        FROM fact_faf f
        JOIN dim_sctg s ON s.sctg2 = f.sctg2
        WHERE ((f.flow_type = 'domestic' AND f.is_interzone = 1)
           OR f.flow_type = 'import')
          AND s.storage_class <> 'Bulk (non-warehouse)'
          AND f.year IN (2018, 2024)
        GROUP BY f.dms_dest, f.year
    ) f
    GROUP BY f.dms_dest
),
cpi AS (
    SELECT
        MAX(CASE WHEN year = 2018 THEN cpi_u END) AS cpi_18,
        MAX(CASE WHEN year = 2024 THEN cpi_u END) AS cpi_24
    FROM dim_cpi
),
combined AS (
    SELECT
        r.faf_region_id,
        r.faf_region_name_short,
        m.forhire_carriers,
        m.owner_op_carriers,
        ROUND(100.0 * m.owner_op_carriers / NULLIF(m.forhire_carriers, 0), 1) AS owner_op_share_pct,
        m.fmcsa_drivers,
        m.fmcsa_cdl_drivers,
        m.new_carriers_2024,
        COALESCE(sc.trade_school_sites, 0) AS trade_school_sites,
        ROUND(1000.0 * COALESCE(sc.trade_school_sites, 0) / NULLIF(m.fmcsa_drivers, 0), 2) AS schools_per_1k_drivers,
        LN(NULLIF(fr.tons_2024, 0) / NULLIF(fr.tons_2018, 0)) * 100.0 AS warehousable_ton_log_chg,
        (
            (MAX(CASE WHEN t.year = 2024 THEN t.truck_wages / NULLIF(t.truck_emp, 0) END)
             / (MAX(CASE WHEN t.year = 2018 THEN t.truck_wages / NULLIF(t.truck_emp, 0) END) * (MAX(cpi.cpi_24) / MAX(cpi.cpi_18))))
            - 1.0
        ) * 100.0 AS real_driver_pay_growth_pct
    FROM dim_faf_region r
    JOIN fmcsa_region m ON m.faf_region_id = r.faf_region_id
    JOIN freight_region fr ON fr.faf_region_id = r.faf_region_id
    JOIN trucking_qcew t ON t.faf_region_id = r.faf_region_id
    LEFT JOIN schools_2024 sc ON sc.faf_region_id = r.faf_region_id
    CROSS JOIN cpi
    WHERE r.faf_region_name LIKE '%CFS Area%'
      AND r.faf_region_name NOT LIKE 'Remainder of%'
    GROUP BY
        r.faf_region_id, r.faf_region_name_short,
        m.forhire_carriers, m.owner_op_carriers, m.fmcsa_drivers, m.fmcsa_cdl_drivers,
        m.new_carriers_2024, sc.trade_school_sites, fr.tons_2018, fr.tons_2024
    HAVING m.fmcsa_drivers >= 1000
)
SELECT
    faf_region_id,
    faf_region_name_short,
    forhire_carriers,
    owner_op_share_pct,
    fmcsa_drivers,
    new_carriers_2024,
    trade_school_sites,
    schools_per_1k_drivers,
    ROUND(real_driver_pay_growth_pct, 1) AS real_driver_pay_growth_pct,
    ROUND(warehousable_ton_log_chg, 1)   AS warehousable_ton_log_chg,
    ROUND(
        100.0 * (
            PERCENT_RANK() OVER (ORDER BY real_driver_pay_growth_pct)
            + PERCENT_RANK() OVER (ORDER BY new_carriers_2024 / NULLIF(forhire_carriers, 0))
            + PERCENT_RANK() OVER (ORDER BY warehousable_ton_log_chg)
            + (1.0 - PERCENT_RANK() OVER (ORDER BY schools_per_1k_drivers))
        ) / 4.0,
        1
    ) AS cdl_opportunity_score
FROM combined
ORDER BY cdl_opportunity_score DESC;
