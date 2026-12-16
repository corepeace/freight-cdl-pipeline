-- =====================================================================
-- Carrier and Warehouse Worksite Size on Canonical Balanced Panel
-- (2018–2025, Private NAICS 484 Trucking & 493 Warehousing)
--
-- Uses is_bal_2025 = 1 so county composition does not shift across years
-- due to BLS confidentiality suppression (eliminating artificial spikes).
-- Also joins FMCSA active carrier & owner-operator totals per region.
-- =====================================================================
WITH qcew_balanced AS (
    SELECT
        x.faf_region_id,
        r.faf_region_name,
        q.industry_code,
        q.year,
        SUM(q.annual_avg_estabs) AS establishments,
        SUM(q.emp_bal_2025)      AS employment,
        COUNT(*)                 AS balanced_counties
    FROM fact_qcew q
    JOIN xwalk_region_county x ON x.area_fips = q.area_fips
    JOIN dim_faf_region r ON r.faf_region_id = x.faf_region_id
    WHERE q.own_code = 5
      AND q.industry_code IN ('484', '493')
      AND q.is_bal_2025 = 1
      AND q.year BETWEEN 2018 AND 2025
    GROUP BY x.faf_region_id, r.faf_region_name, q.industry_code, q.year
),
fmcsa_reg AS (
    SELECT
        x.faf_region_id,
        SUM(m.forhire_carriers)  AS fmcsa_forhire_carriers,
        SUM(m.owner_op_carriers) AS fmcsa_owner_ops
    FROM fact_fmcsa_county m
    JOIN xwalk_region_county x ON x.area_fips = m.area_fips
    GROUP BY x.faf_region_id
)
SELECT
    qb.*,
    fm.fmcsa_forhire_carriers,
    fm.fmcsa_owner_ops
FROM qcew_balanced qb
LEFT JOIN fmcsa_reg fm ON fm.faf_region_id = qb.faf_region_id
ORDER BY qb.faf_region_id, qb.industry_code, qb.year;
