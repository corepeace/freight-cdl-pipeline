-- Freight–Labor Decision Intelligence Platform: Freight & Labor Growth Analysis
-- MySQL 8.0 schema (Cloud MySQL), matching the 7-table + bridge star design.
-- Replaces the flat `qcew_freight_labor` table with the normalized structure.
-- Run this against `defaultdb` on Aiven.

-- ========== DIMENSION TABLES ==========

CREATE TABLE dim_county (
    area_fips   CHAR(5)       PRIMARY KEY,
    area_title  VARCHAR(100)  NOT NULL,
    state_name  VARCHAR(50)   NOT NULL
) ENGINE=InnoDB;

CREATE TABLE dim_naics (
    industry_code  VARCHAR(6)    PRIMARY KEY,
    industry_title VARCHAR(100)  NOT NULL
) ENGINE=InnoDB;

CREATE TABLE dim_faf_region (
    faf_region_id   VARCHAR(10)  PRIMARY KEY,
    faf_region_name VARCHAR(100)
) ENGINE=InnoDB;

CREATE TABLE dim_sctg (
    sctg2           VARCHAR(2)   PRIMARY KEY,
    commodity_title VARCHAR(150)
) ENGINE=InnoDB;

CREATE TABLE dim_mode (
    dms_mode    VARCHAR(2)  PRIMARY KEY,
    mode_title  VARCHAR(50)
) ENGINE=InnoDB;

-- ========== BRIDGE TABLE ==========
-- Resolves the QCEW (county) <-> FAF (region) granularity mismatch.
-- Many-to-one: multiple counties can map to one FAF region.

CREATE TABLE xwalk_region_county (
    area_fips     CHAR(5)     NOT NULL,
    faf_region_id VARCHAR(10) NOT NULL,
    PRIMARY KEY (area_fips, faf_region_id),
    FOREIGN KEY (area_fips) REFERENCES dim_county(area_fips),
    FOREIGN KEY (faf_region_id) REFERENCES dim_faf_region(faf_region_id)
) ENGINE=InnoDB;

-- ========== FACT TABLES ==========

CREATE TABLE fact_qcew (
    area_fips             CHAR(5)      NOT NULL,
    own_code              TINYINT      NOT NULL,          -- 5 = Private (this extract's scope)
    industry_code         VARCHAR(6)   NOT NULL,
    year                  SMALLINT     NOT NULL,
    annual_avg_estabs     INT,
    annual_avg_emplvl     INT,                             -- NULL = BLS-suppressed, not zero
    total_annual_wages    BIGINT,                           -- NULL = BLS-suppressed, not zero
    taxable_annual_wages  BIGINT,
    annual_contributions  BIGINT,
    annual_avg_wkly_wage  INT,
    avg_annual_pay        INT,
    is_suppressed         BOOLEAN      NOT NULL DEFAULT FALSE,
    PRIMARY KEY (area_fips, own_code, industry_code, year),
    FOREIGN KEY (area_fips) REFERENCES dim_county(area_fips),
    FOREIGN KEY (industry_code) REFERENCES dim_naics(industry_code)
) ENGINE=InnoDB;

CREATE TABLE fact_faf (
    dms_orig       VARCHAR(10) NOT NULL,
    dms_dest       VARCHAR(10) NOT NULL,
    sctg2          VARCHAR(2)  NOT NULL,
    dms_mode       VARCHAR(2)  NOT NULL,
    trade_type     TINYINT     NOT NULL,
    year           SMALLINT    NOT NULL,                    -- melted from FAF's wide tons{yy}/value{yy} columns
    tons           DECIMAL(14,2),
    value          DECIMAL(14,2),
    is_preliminary BOOLEAN     NOT NULL DEFAULT FALSE,       -- TRUE for year = 2024 only
    PRIMARY KEY (dms_orig, dms_dest, sctg2, dms_mode, trade_type, year),
    FOREIGN KEY (dms_orig) REFERENCES dim_faf_region(faf_region_id),
    FOREIGN KEY (dms_dest) REFERENCES dim_faf_region(faf_region_id),
    FOREIGN KEY (sctg2) REFERENCES dim_sctg(sctg2),
    FOREIGN KEY (dms_mode) REFERENCES dim_mode(dms_mode)
) ENGINE=InnoDB;

-- ========== USEFUL INDEXES ==========
CREATE INDEX idx_fact_qcew_year_industry ON fact_qcew(year, industry_code);
CREATE INDEX idx_fact_faf_year ON fact_faf(year);
CREATE INDEX idx_xwalk_region ON xwalk_region_county(faf_region_id);

-- Drop the old flat table once fact_qcew is verified loaded and row counts checked:
-- DROP TABLE IF EXISTS qcew_freight_labor;
