-- =====================================================================
-- CDL market drill-down: inbound truck tons by region and commodity
--
-- Feeds Question/cdl_dashboard.py (commodity mix for a selected region),
-- run live with pd.read_sql(). One row per FAF region x SCTG2 commodity x
-- year, for 2018 and 2023 only.
--
-- Use it to ask which CDL endorsements a market likely needs. For example,
-- a high share of fuels and chemicals points to hazmat and tanker training.
-- That is a hypothesis to check with local carriers, not a measured need.
-- =====================================================================
SELECT
    f.dms_dest AS faf_region_id,
    f.year,
    f.sctg2,
    s.commodity_title,
    SUM(f.tons_thousand) AS tons_thousand
FROM fact_faf f
JOIN dim_sctg s
    ON s.sctg2 = f.sctg2
WHERE f.is_preliminary = FALSE
  AND f.year IN (2018, 2023)
GROUP BY f.dms_dest, f.year, f.sctg2, s.commodity_title
ORDER BY f.dms_dest, f.year, tons_thousand DESC;
