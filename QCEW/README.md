# QCEW freight-labor data

> **Purpose**
> Prepare county-level employment and wage measures for freight-related
> industries, then load them into Aiven MySQL so the project can analyze labor
> conditions alongside freight activity.

The active QCEW dataset covers **2018–2023**, **private-sector** employers,
and two industries:

| NAICS | Industry |
|---|---|
| `484` | Truck transportation |
| `493` | Warehousing and storage |

It includes county-level establishments, employment, and wage measures. BLS
suppressed measures are represented as missing values and marked with
`is_suppressed`; they should not be interpreted as zero.

## The workflow

```mermaid
flowchart LR
    subgraph SOURCE["1 · BLS DATA SOURCES"]
        API[("Annual QCEW industry data<br/>2018–2023 · NAICS 484 + 493")]
        TITLES[("BLS area + industry title tables")]
    end

    subgraph PREP["2 · PREPARE THE QCEW TABLES"]
        CLEAN["clean_qcew.py"]
        FACT[["fact_qcew_2018_2023.csv"]]
        COUNTY[["dim_county.csv"]]
        NAICS[["dim_naics.csv"]]
    end

    subgraph DB["3 · LOAD INTO AIVEN"]
        SCHEMA["schema_mysql.sql<br/>run in Workbench first"]
        ENV[("aiven_config.env<br/>private credentials")]
        LOADER["load_qcew_normalized.py"]
        MYSQL[("Aiven MySQL")]
    end

    API --> CLEAN
    TITLES --> CLEAN
    CLEAN --> FACT
    CLEAN --> COUNTY
    CLEAN --> NAICS
    SCHEMA -. creates database tables .-> MYSQL
    ENV --> LOADER
    FACT --> LOADER
    COUNTY --> LOADER
    NAICS --> LOADER
    LOADER --> MYSQL

    classDef source fill:#e8f1ff,stroke:#3674c5,color:#142b4a
    classDef script fill:#fff4d6,stroke:#c58b13,color:#44320b
    classDef output fill:#e7f6ec,stroke:#3d995c,color:#173b22
    classDef sensitive fill:#fde8e7,stroke:#c43c35,color:#4b1715
    class API,TITLES source
    class CLEAN,LOADER,SCHEMA script
    class FACT,COUNTY,NAICS,MYSQL output
    class ENV sensitive
```

## What the main scripts do

### `download_raw_qcew.py` — download the raw source files

Run this separate script to save the unfiltered annual QCEW CSVs from BLS into
the `raw data source` folder beside the scripts:

```powershell
& $python .\download_raw_qcew.py
```

Use the `$python` executable set in the Quick start section below.
It downloads one CSV for each year from 2018 through 2023 for NAICS 484
(truck transportation) and 493 (warehousing and storage). Files are named
`qcew_<year>_naics_<code>_<industry>.csv`. These are raw BLS downloads; they
have not been filtered to county/private-sector rows or cleaned for suppressed
measures. The script creates the output folder if it does not already exist.

### `clean_qcew.py` — download and prepare

This is the standard way to rebuild the QCEW tables. It:

1. Downloads annual QCEW slices for each year from 2018 through 2023 for NAICS
   484 and 493.
2. Reports whether geography levels appear across all years.
3. Keeps county-level rows (`agglvl_code == 75`) for private employers
   (`own_code == 5`).
4. Replaces measures on BLS-disclosed-as-suppressed rows with missing values
   and sets `is_suppressed`.
5. Downloads BLS area and industry title tables to produce the lookup files.

**The BLS download addresses are embedded in `clean_qcew.py`.** The script
builds them automatically; you do not need to download the annual QCEW slices
manually or edit a separate source-link file. Its URL patterns are:

- Annual industry slice:
  `https://data.bls.gov/cew/data/api/{year}/a/industry/{industry}.csv`
- BLS title table:
  `https://data.bls.gov/cew/doc/titles/{name}/{name}_titles.csv`
  (`name` is `area` or `industry`)

For example, the script requests the [2023 NAICS 484 QCEW slice](https://data.bls.gov/cew/data/api/2023/a/industry/484.csv),
the [BLS area title table](https://data.bls.gov/cew/doc/titles/area/area_titles.csv),
and the [BLS industry title table](https://data.bls.gov/cew/doc/titles/industry/industry_titles.csv).

### `load_qcew_normalized.py` — load the prepared CSVs

This script reads `aiven_config.env` and appends the three generated CSVs to
the corresponding Aiven tables, in foreign-key order:

```text
dim_naics.csv → dim_naics
dim_county.csv → dim_county
fact_qcew_2018_2023.csv → fact_qcew
```

After loading, it reports the fact-table row count, number of suppressed rows,
and count of duplicate fact keys.

> [!WARNING]
> The loader uses append mode. Running it again does not replace existing
> rows; it may create duplicate dimension records or fail on primary-key
> conflicts. Check the database before rerunning it.

## Quick start

Run PowerShell from this folder. If `python` is not recognized, use the full
Python executable path installed on your computer. For the Python installation
used in this project:

```powershell
$python = 'C:\Users\Lenovo\AppData\Local\Python\pythoncore-3.14-64\python.exe'
```

### 1. Prepare or rebuild the CSVs

```powershell
& $python .\clean_qcew.py
```

This requires an internet connection to reach BLS. It writes or overwrites:

- `fact_qcew_2018_2023.csv`
- `dim_county.csv`
- `dim_naics.csv`

### 2. Prepare the database, if needed

Run `schema_mysql.sql` against the Aiven `defaultdb` in MySQL Workbench before
loading, if the required tables have not already been created.

> [!CAUTION]
> The schema includes QCEW, FAF, and county-to-FAF crosswalk tables. Review it
> before running against a database that already contains tables or data.
> `load_qcew_normalized.py` itself only loads the three QCEW CSVs listed above;
> it does not populate the FAF tables or the crosswalk.

### 3. Load into Aiven (only when intended)

Make sure `aiven_config.env` is in this folder and contains `DB_HOST`,
`DB_USER`, `DB_PASSWORD`, `DB_PORT`, and `DB_NAME`. Keep it private. Then run:

```powershell
& $python .\load_qcew_normalized.py
```

## Files in this folder

| File | Role in the workflow |
|---|---|
| `download_raw_qcew.py` | Downloads the original annual QCEW CSVs into `raw data source/`. |
| `clean_qcew.py` | Active BLS downloader and CSV-preparation script. |
| `load_qcew_normalized.py` | Loads the three prepared QCEW CSVs into Aiven. |
| `schema_mysql.sql` | Creates the normalized project schema, including QCEW, FAF, and crosswalk tables. |
| `aiven_config.env` | Private Aiven connection settings. Do not share or commit. |
| `fact_qcew_2018_2023.csv` | QCEW fact data: one row per county, ownership, industry, and year. |
| `dim_county.csv` | County FIPS codes and county/state names. |
| `dim_naics.csv` | NAICS codes and industry titles. |
| `qcew_2024_2025_combined_freight_labor.csv` | Separate 2024–2025 combined extract; not read by the normalized loader. |
| `ARCHIVE/` | Older processing script and a combined 2024–2025 extract for reference. |

The two preparation scripts that were previously in the main folder are not
both part of the current run sequence. `clean_qcew.py` is the documented
current workflow; see `ARCHIVE/process_combined_qcew.py` only if you need to
refer back to the older processing version.

The original 2024 and 2025 annual single-file extracts are not included in the
repository because each is larger than GitHub's 100 MB per-file limit. The
archived combined extract is retained because it is smaller; it is not an
input to the current loader.

## How QCEW fits the semester project

QCEW provides the **labor-side measures**—employment and wages in trucking and
warehousing. The FAF workflow provides the **freight-activity measures**.
Together they support the project's comparison of freight activity with
freight-industry labor conditions over time.

QCEW observations here are at the **county** level, while FAF observations are
at the **FAF-region** level. The project needs a documented county-to-region
crosswalk or another justified aggregation method before making geographic
comparisons or calculating a Gap Index. The schema defines an
`xwalk_region_county` table, but this QCEW loader does not populate it.

## Files not used by the current loader

The active loader reads only:

```text
aiven_config.env
dim_naics.csv
dim_county.csv
fact_qcew_2018_2023.csv
```

`qcew_2024_2025_combined_freight_labor.csv` and the files in `ARCHIVE/` may
still be useful for other analyses or historical reference, but they are not
inputs to `load_qcew_normalized.py`.
