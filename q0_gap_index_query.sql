-- =====================================================================
-- Regional Hiring vs. Freight Gap Panel (2018–2024)
--
-- Canonical query matching Python analytics_core.py and dashboard_app.py:
--   * Uses the pre-validated balanced county panel (is_bal_2024 = 1)
--     so SQL and app results match identically without suppression drift.
--   * Filters freight to warehousable inbound cargo (excluding
--     'Bulk (non-warehouse)' commodities such as gravel, coal, and crude),
--     separating inter-zone line-haul inbound (is_interzone = 1) and
--     Domestic + Import flows (flow_type = 'dom_import') across modes
--     1 (Truck), 2 (Rail), and 5 (Intermodal).
--   * Joins dim_cpi for annual CPI-U inflation deflation.
-- =====================================================================
WITH labor AS (
    SELECT
        x.faf_region_id,
        q.year,
        SUM(q.emp_bal_2024)                                   AS emp_total,
        SUM(q.wages_bal_2024)                                 AS total_wages,
        SUM(q.annual_avg_estabs)                              AS estabs_total,
        SUM(CASE WHEN q.is_suppressed = 1 THEN 1 ELSE 0 END)  AS suppressed_rows,
        COUNT(*)                                              AS county_rows
    FROM fact_qcew q
    JOIN xwalk_region_county x ON q.area_fips = x.area_fips
    WHERE q.own_code = 5
      AND q.industry_code IN ('484', '493')
      AND q.is_bal_2024 = 1
      AND q.year IN (2018, 2024)
    GROUP BY x.faf_region_id, q.year
),
freight AS (
    SELECT
        f.dms_dest AS faf_region_id,
        f.year,
        SUM(f.tons_thousand)                                              AS warehousable_tons_k,
        SUM(f.value_million)                                              AS warehousable_value_m,
        SUM(CASE WHEN f.dms_mode = '1' THEN f.tons_thousand ELSE 0 END)   AS truck_tons_k,
        SUM(CASE WHEN f.dms_mode IN ('2','5') THEN f.tons_thousand ELSE 0 END) AS rail_intermodal_tons_k
    FROM fact_faf f
    JOIN dim_sctg s ON s.sctg2 = f.sctg2
    WHERE ((f.flow_type = 'domestic' AND f.is_interzone = 1)
       OR f.flow_type = 'import')
      AND s.storage_class <> 'Bulk (non-warehouse)'
      AND f.year IN (2018, 2024)
    GROUP BY f.dms_dest, f.year
)
SELECT
    r.faf_region_id                                           AS faf_zone,
    r.faf_region_name,
    r.faf_region_name_short,
    f.year,
    c.cpi_u,
    f.warehousable_tons_k,
    f.warehousable_value_m,
    f.truck_tons_k,
    f.rail_intermodal_tons_k,
    l.emp_total,
    l.total_wages,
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
JOIN dim_cpi c
    ON c.year = f.year
ORDER BY f.faf_region_id, f.year;
