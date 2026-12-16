-- Freight & Warehouse Site-Selection Decision-Intelligence Platform
-- Canonical MySQL 8.0 Star Schema (Lean Warehouse Architecture)
-- Heavy filtering, suppression remediation, and balanced-panel prep are
-- executed in Pandas prior to loading so Azure MySQL stores compact,
-- query-ready tables with 100% SQL-to-app metric consistency.

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS fact_fmcsa_county;
DROP TABLE IF EXISTS fact_faf;
DROP TABLE IF EXISTS fact_qcew;
DROP TABLE IF EXISTS xwalk_region_county;
DROP TABLE IF EXISTS dim_mode;
DROP TABLE IF EXISTS dim_sctg;
DROP TABLE IF EXISTS dim_faf_region;
DROP TABLE IF EXISTS dim_cpi;
DROP TABLE IF EXISTS dim_naics;
DROP TABLE IF EXISTS dim_county;

SET FOREIGN_KEY_CHECKS = 1;

-- ========== DIMENSION TABLES ==========

CREATE TABLE dim_county (
    area_fips   CHAR(5)       PRIMARY KEY,
    area_title  VARCHAR(120)  NOT NULL,
    state_name  VARCHAR(60)   NOT NULL
) ENGINE=InnoDB;

CREATE TABLE dim_naics (
    industry_code  VARCHAR(10)   PRIMARY KEY,
    industry_title VARCHAR(150)  NOT NULL
) ENGINE=InnoDB;

CREATE TABLE dim_cpi (
    year   SMALLINT       PRIMARY KEY,
    cpi_u  DECIMAL(8,3)   NOT NULL
) ENGINE=InnoDB;

CREATE TABLE dim_faf_region (
    faf_region_id         VARCHAR(10)   PRIMARY KEY,
    faf_region_name_short VARCHAR(100)  NOT NULL,
    faf_region_name       VARCHAR(120)  NOT NULL
) ENGINE=InnoDB;

CREATE TABLE dim_sctg (
    sctg2           VARCHAR(2)    PRIMARY KEY,
    commodity_title VARCHAR(150)  NOT NULL,
    storage_class   VARCHAR(40)   NOT NULL
) ENGINE=InnoDB;

CREATE TABLE dim_mode (
    dms_mode    VARCHAR(2)   PRIMARY KEY,
    mode_title  VARCHAR(60)  NOT NULL
) ENGINE=InnoDB;

-- ========== SPATIAL BRIDGE TABLE ==========

CREATE TABLE xwalk_region_county (
    area_fips     CHAR(5)     NOT NULL,
    faf_region_id VARCHAR(10) NOT NULL,
    PRIMARY KEY (area_fips, faf_region_id),
    FOREIGN KEY (area_fips) REFERENCES dim_county(area_fips),
    FOREIGN KEY (faf_region_id) REFERENCES dim_faf_region(faf_region_id)
) ENGINE=InnoDB;

-- ========== FACT TABLES ==========

CREATE TABLE fact_qcew (
    area_fips          CHAR(5)      NOT NULL,
    own_code           TINYINT      NOT NULL,
    industry_code      VARCHAR(10)  NOT NULL,
    year               SMALLINT     NOT NULL,
    annual_avg_estabs  INT,
    annual_avg_emplvl  INT,                       -- NULL = BLS-suppressed, never 0
    total_annual_wages BIGINT,                    -- NULL = BLS-suppressed, never 0
    avg_annual_pay     INT,
    is_suppressed      TINYINT(1)   NOT NULL DEFAULT 0,
    emp_bal_2024       DOUBLE,                    -- Canonical 2018-2024 balanced panel
    wages_bal_2024     DOUBLE,
    is_bal_2024        TINYINT(1)   NOT NULL DEFAULT 0,
    emp_bal_2025       DOUBLE,                    -- Canonical 2018-2025 balanced panel
    wages_bal_2025     DOUBLE,
    is_bal_2025        TINYINT(1)   NOT NULL DEFAULT 0,
    is_naics22_jump    TINYINT(1)   NOT NULL DEFAULT 0,
    PRIMARY KEY (area_fips, own_code, industry_code, year),
    FOREIGN KEY (area_fips) REFERENCES dim_county(area_fips),
    FOREIGN KEY (industry_code) REFERENCES dim_naics(industry_code)
) ENGINE=InnoDB;

CREATE TABLE fact_faf (
    dms_dest        VARCHAR(10)   NOT NULL,
    sctg2           VARCHAR(2)    NOT NULL,
    dms_mode        VARCHAR(2)    NOT NULL,       -- 1=Truck, 2=Rail, 5=Intermodal
    flow_type       VARCHAR(20)   NOT NULL,       -- domestic, import, export_staging
    is_interzone    TINYINT(1)    NOT NULL,       -- 1=inter-zone inbound, 0=local intra-zone
    year            SMALLINT      NOT NULL,
    tons_thousand   DECIMAL(14,4) NOT NULL,
    value_million   DECIMAL(14,4) NOT NULL,
    is_preliminary  TINYINT(1)    NOT NULL DEFAULT 0,
    PRIMARY KEY (dms_dest, sctg2, dms_mode, flow_type, is_interzone, year),
    FOREIGN KEY (dms_dest) REFERENCES dim_faf_region(faf_region_id),
    FOREIGN KEY (sctg2) REFERENCES dim_sctg(sctg2),
    FOREIGN KEY (dms_mode) REFERENCES dim_mode(dms_mode)
) ENGINE=InnoDB;

CREATE TABLE fact_fmcsa_county (
    area_fips           CHAR(5) PRIMARY KEY,
    forhire_carriers    INT     NOT NULL,
    owner_op_carriers   INT     NOT NULL,
    total_power_units   INT     NOT NULL,
    fmcsa_drivers       INT     NOT NULL,
    fmcsa_cdl_drivers   INT     NOT NULL,
    new_carriers_2023   INT     NOT NULL,
    new_carriers_2024   INT     NOT NULL,
    new_carriers_2025   INT     NOT NULL,
    cold_food_carriers  INT     NOT NULL,
    intermodal_carriers INT     NOT NULL,
    FOREIGN KEY (area_fips) REFERENCES dim_county(area_fips)
) ENGINE=InnoDB;

-- ========== PERFORMANCE INDEXES ==========

CREATE INDEX idx_qcew_year_ind_bal ON fact_qcew(year, industry_code, is_bal_2024);
CREATE INDEX idx_faf_year_mode_flow ON fact_faf(year, dms_mode, flow_type, is_interzone);
CREATE INDEX idx_xwalk_region ON xwalk_region_county(faf_region_id);
