# Part 2: Relational Database Schema & Data Staging

**Course:** ANLY 615 — Relational Database Analytics  
**Semester Project:** Freight–Labor Gap Analysis (2018–2023)  
**Database Host:** Aiven Cloud MySQL 8.0 (AWS `us-east-1`, Port 27000, Mandatory TLS)

---

## 1. Database Provisioning & Hosting Infrastructure

### Cloud Hosting Overview
The relational database for this project is provisioned and hosted on **Aiven for MySQL 8.0**, an enterprise-grade managed cloud database service.

* **Cloud Provider & Region:** Amazon Web Services (AWS) — US East (N. Virginia, `us-east-1`).
* **Database Engine:** MySQL 8.0.x Community Edition (InnoDB storage engine).
* **Service Name:** `freight-labor-db`
* **Host Endpoint:** `freight-labor-db-provisioning.l.aivencloud.com`
* **Port:** `27000`
* **Default Database:** `defaultdb`
* **Character Set & Collation:** `utf8mb4` / `utf8mb4_unicode_ci`

### Security, Authentication & TLS/SSL Encryption
1. **Mandatory In-Transit Encryption:**
   * Aiven strictly enforces TLS 1.2+ encryption for all incoming client traffic. Unencrypted TCP connections on port 27000 are refused by default.
   * Client connections use SSL mode (`ssl.create_default_context()`). In MySQL Workbench, connections use the **SSL "Require"** mode.
2. **Credential Management:**
   * Database credentials are never hard-coded in public source code.
   * Python scripts and notebooks dynamically load credentials from environment variables (`DATABASE_URL`) or from a local, git-ignored configuration file (`CrossWalk/aiven_config.env`):
     ```env
     DB_HOST=freight-labor-db-provisioning.l.aivencloud.com
     DB_PORT=27000
     DB_USER=avnadmin
     DB_PASSWORD=********************
     DB_NAME=defaultdb
     ```

---

## 2. Initial Schema Execution via MySQL Workbench

The database schema was initialized and configured using **MySQL Workbench** before any data was loaded:

1. **Workbench Connection:** A new connection was created in MySQL Workbench pointing to `freight-labor-db-provisioning.l.aivencloud.com` on port `27000` with the administrative username `avnadmin` and SSL enabled.
2. **DDL Script Execution:**
   * **[`schema_mysql.sql`](./schema_mysql.sql)** was executed against `defaultdb`. This script created the initial 7 normalized tables + 1 spatial bridge table, defined column data types, established primary keys and foreign key constraints, and built initial performance indexes.
   * **[`fix_faf_schema.sql`](./fix_faf_schema.sql)** was executed to optimize `dim_faf_region` (adding `faf_region_name_short` for chart labeling) and rebuild `fact_faf` to match the exact truck-flow grain (`dms_dest`, `sctg2`, `year`, `tons_thousand`, `value_million`).

---

## 3. Relational Schema Architecture (8 Tables Total)

The schema resolves the geographic mismatch between county-level labor records (BLS QCEW) and metropolitan freight zones (FAF5) using a **5 Dimension + 1 Spatial Bridge + 2 Fact Table** design:

```text
  +-------------------+         +-----------------------+         +--------------------+
  |    dim_county     |         |  xwalk_region_county  |         |   dim_faf_region   |
  +-------------------+         +-----------------------+         +--------------------+
  | PK  area_fips     |<--------| PK,FK1 area_fips      |    +--->| PK  faf_region_id  |
  |     area_title    |         | PK,FK2 faf_region_id  |----+    |     faf_name_short |
  |     state_name    |         +-----------------------+         |     faf_name       |
  +-------------------+                                           +--------------------+
          ^                                                                 ^
          |                                                                 |
  +-------------------+                                           +--------------------+
  |     fact_qcew     |                                           |      fact_faf      |
  +-------------------+                                           +--------------------+
  | PK,FK1 area_fips  |                                           | PK,FK1 dms_dest    |
  | PK     own_code   |                                           | PK,FK2 sctg2       |----+
  | PK,FK2 ind_code   |----+                                      | PK     year        |  | |
  | PK     year       |    |                                      |        tons_k      |  | |
  |        estabs     |    |                                      |        value_musd  |  | |
  |        employment |    |                                      +--------------------+  | |
  |        wages      |    |                                                |             | |
  |        suppressed |    |                                                v             | |
  +-------------------+    |                                       +----------------+     | |
          |                |                                       |    dim_mode    |     | |
          v                |                                       +----------------+     | |
  +-------------------+    |                                       | PK  dms_mode   |<----+ |
  |     dim_naics     |    |                                       |     mode_title |       |
  +-------------------+    |                                       +----------------+       |
  | PK  industry_code |<---+                                                                |
  |     industry_title|                                                                     v
  +-------------------+                                                            +----------------+
                                                                                   |    dim_sctg    |
                                                                                   +----------------+
                                                                                   | PK  sctg2      |
                                                                                   |     commodity  |
                                                                                   +----------------+
```

### Table Metadata, Data Types & Key Constraints

| Table Name | Entity Type | Rows | Primary Key | Foreign Keys & Constraints |
|---|---|:---:|---|---|
| **`dim_county`** | Dimension | 3,142 | `area_fips CHAR(5)` | None (Root geographic dimension) |
| **`dim_naics`** | Dimension | 2 | `industry_code VARCHAR(6)` | None (`484` Trucking, `493` Warehousing) |
| **`dim_faf_region`** | Dimension | 132 | `faf_region_id VARCHAR(10)` | None (132 metropolitan and rest-of-state freight zones) |
| **`dim_sctg`** | Dimension | 43 | `sctg2 VARCHAR(2)` | None (43 standard commodity groups) |
| **`dim_mode`** | Dimension | 8 | `dms_mode VARCHAR(2)` | None (`1` = Truck) |
| **`xwalk_region_county`** | Spatial Bridge | 3,142 | `(area_fips, faf_region_id)` | • `FK1: area_fips -> dim_county(area_fips)`<br>• `FK2: faf_region_id -> dim_faf_region(faf_region_id)` |
| **`fact_qcew`** | Fact Table | 37,704 | `(area_fips, own_code, industry_code, year)` | • `FK1: area_fips -> dim_county(area_fips)`<br>• `FK2: industry_code -> dim_naics(industry_code)` |
| **`fact_faf`** | Fact Table | 34,056 | `(dms_dest, sctg2, year)` | • `FK1: dms_dest -> dim_faf_region(faf_region_id)`<br>• `FK2: sctg2 -> dim_sctg(sctg2)` |

### Performance Indexing Strategy
To optimize high-throughput analytical queries, compound B-tree indexes were created on foreign key joins and temporal filters:
* `idx_fact_qcew_year_industry` ON `fact_qcew(year, industry_code)`
* `idx_fact_faf_year` ON `fact_faf(year)`
* `idx_xwalk_region` ON `xwalk_region_county(faf_region_id)`

---

## 4. Data Staging & Population Workflow

To enforce referential integrity and avoid foreign key constraint violations, data was loaded into Aiven MySQL in strict dependency order:

```text
  [Phase 1: Dimensions]
      ├── dim_naics
      ├── dim_county
      ├── dim_faf_region
      ├── dim_sctg
      └── dim_mode
            │
            ▼
  [Phase 2: Bridge Table]
      └── xwalk_region_county  (Verifies 100% county FIPS and FAF region matching)
            │
            ▼
  [Phase 3: Fact Tables]
      ├── fact_qcew           (37,704 rows streamed with chunksize=5000)
      └── fact_faf            (34,056 rows streamed with chunksize=5000)
```

### Staging Procedures & Python Loaders
* **`QCEW/load_qcew_normalized.py`**: Stages `dim_naics`, `dim_county`, and `fact_qcew` using SQLAlchemy batch insertion (`chunksize=5000`, `pool_pre_ping=True`).
* **`FAF_BTS/load_faf_normalized.py`**: Stages `dim_sctg`, `dim_mode`, `dim_faf_region`, and `fact_faf`.
* **`CrossWalk/load_xwalk_region_county.py`**: Executes a transactional full-refresh (`DELETE` followed by batch `INSERT`) inside a single database transaction, ensuring atomicity and zero orphaned counties.

---

## 5. Post-Staging Verification SQL Query

The following SQL query was executed in MySQL Workbench to verify complete, error-free staging across all 8 tables:

```sql
USE defaultdb;

-- Table Row Count Verification Audit
SELECT 'dim_county'          AS table_name, COUNT(*) AS row_count FROM dim_county
UNION ALL
SELECT 'dim_naics'           AS table_name, COUNT(*) AS row_count FROM dim_naics
UNION ALL
SELECT 'dim_faf_region'      AS table_name, COUNT(*) AS row_count FROM dim_faf_region
UNION ALL
SELECT 'dim_sctg'            AS table_name, COUNT(*) AS row_count FROM dim_sctg
UNION ALL
SELECT 'dim_mode'            AS table_name, COUNT(*) AS row_count FROM dim_mode
UNION ALL
SELECT 'xwalk_region_county' AS table_name, COUNT(*) AS row_count FROM xwalk_region_county
UNION ALL
SELECT 'fact_qcew'           AS table_name, COUNT(*) AS row_count FROM fact_qcew
UNION ALL
SELECT 'fact_faf'            AS table_name, COUNT(*) AS row_count FROM fact_faf;

-- Primary Key Duplicate Verification (Must return 0 for all tables)
SELECT 'fact_qcew_dups' AS check_name, COUNT(*) AS duplicate_count
FROM (
    SELECT area_fips, own_code, industry_code, year
    FROM fact_qcew
    GROUP BY area_fips, own_code, industry_code, year
    HAVING COUNT(*) > 1
) q_dups
UNION ALL
SELECT 'fact_faf_dups' AS check_name, COUNT(*) AS duplicate_count
FROM (
    SELECT dms_dest, sctg2, year
    FROM fact_faf
    GROUP BY dms_dest, sctg2, year
    HAVING COUNT(*) > 1
) f_dups;
```

---

## 6. Directory File Index

* **[`schema_mysql.sql`](./schema_mysql.sql)**: Master DDL script defining tables, data types, primary keys, foreign keys, and indexes.
* **[`fix_faf_schema.sql`](./fix_faf_schema.sql)**: Optimization migration script for `dim_faf_region` and `fact_faf`.
* **[`README.md`](./README.md)**: This documentation guide detailing database provisioning, hosting, architecture, and staging procedures.
