-- Fixes the fact_faf / dim_faf_region tables in Aiven to match the
-- data actually produced by clean_faf_full.py, instead of the original
-- 5-key design (dms_orig, dms_mode, trade_type included) that the
-- initial schema_mysql.sql assumed before the DTT/full-file approach
-- was worked out.
--
-- Safe to run: fact_faf has never been loaded (0 rows), so dropping
-- and recreating it loses nothing. dim_faf_region IS referenced by
-- xwalk_region_county's foreign key, so it's altered in place
-- (column added) rather than dropped/recreated.

-- Add the short-name column that build_faf_dims.py's dim_faf_region.csv
-- actually includes (faf_region_id, faf_region_name_short, faf_region_name).
ALTER TABLE dim_faf_region
    ADD COLUMN faf_region_name_short VARCHAR(100) AFTER faf_region_id;

-- Rebuild fact_faf to match fact_faf_truck_2018_2023.csv's real columns:
-- dms_dest, sctg2, year, tons_thousand, value_million, is_preliminary
-- (no dms_orig/dms_mode/trade_type -- those were filtered to a single
-- value each, Truck + Domestic/Import, during cleaning, not kept as
-- dimensions).
DROP TABLE IF EXISTS fact_faf;

CREATE TABLE fact_faf (
    dms_dest        VARCHAR(10)    NOT NULL,
    sctg2           VARCHAR(2)     NOT NULL,
    year            SMALLINT       NOT NULL,
    tons_thousand   DECIMAL(14,4),
    value_million   DECIMAL(14,4),
    is_preliminary  BOOLEAN        NOT NULL DEFAULT FALSE,
    PRIMARY KEY (dms_dest, sctg2, year),
    FOREIGN KEY (dms_dest) REFERENCES dim_faf_region(faf_region_id),
    FOREIGN KEY (sctg2) REFERENCES dim_sctg(sctg2)
) ENGINE=InnoDB;

CREATE INDEX idx_fact_faf_year ON fact_faf(year);
