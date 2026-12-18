# FAF freight data pipeline

> **Final output**
> **Truck** · **Domestic + imports** · **2018–2023** · **By destination region and commodity**
> Flows are summed across origins. 2024 is excluded.

This guide shows how the files fit together, how to prepare the CSVs, and how
to load them into cloud MySQL.

> [!NOTE]
> The required raw input `FAF5.7.1_2018-2024.csv` is intentionally not stored
> in this repository: it is about 663 MB, above GitHub's 100 MB per-file
> limit. Keep a local copy beside `clean_faf_full.py` before running the
> cleaner. The processed output and metadata workbook are included.

## What the project is studying

The platform examines how freight activity relates to the freight
labor force across places and over time. It brings together two complementary
data sources:

| Data source | What it contributes | Geography in the project data |
|---|---|---|
| **FAF** (this folder) | Freight flows: truck tonnage and value by destination and commodity. | FAF domestic regions |
| **QCEW** (prepared in the parent `DATASETS` folder) | Labor-market measures such as employment and wages in freight-related industries, including trucking (NAICS 484) and warehousing (NAICS 493). | Counties |

Together, these datasets let the project compare freight activity with
freight-industry labor measures over the shared years **2018–2023**. The
project's planned **Gap Index** uses these measures to assess differences
between freight activity and labor conditions; its exact formula and
interpretation should be defined in the analysis/proposal, not inferred from
these file-preparation scripts.

### Why this FAF folder matters

The raw FAF file contains many kinds of freight movements. The pipeline here
prepares a focused measure for the project: domestic and import truck flows,
summed across origins, by destination region, commodity, and year. This gives
the analysis a consistent freight-activity dataset to compare with the QCEW
labor data.

> [!IMPORTANT]
> FAF regions and QCEW counties are different geographic units. They cannot
> be compared one-to-one without a geographic crosswalk or another documented
> aggregation method. This folder prepares the FAF data; the broader project
> must handle that geographic alignment before calculating comparisons or the
> Gap Index.

## Pipeline map

```mermaid
flowchart LR
    subgraph SOURCE["1 · SOURCE FILES"]
        RAW[("FAF5.7.1_2018-2024.csv")]
        META[("FAF5_metadata.xlsx")]
    end

    subgraph PREP["2 · PREPARE DATA"]
        BUILD["build_faf_dims.py"]
        REG[["dim_faf_region.csv"]]
        SCTG[["dim_sctg.csv"]]
        CLEAN["clean_faf_full.py"]
        FACT[["fact_faf_truck_2018_2023.csv"]]
    end

    subgraph LOAD["3 · OPTIONAL DATABASE LOAD"]
        ENV[("db_config.env")]
        LOADER["load_faf_normalized.py"]
        DB[("Cloud MySQL")]
    end

    META --> BUILD
    BUILD --> REG
    BUILD --> SCTG
    RAW --> CLEAN
    REG --> CLEAN
    SCTG --> CLEAN
    CLEAN --> FACT
    REG --> LOADER
    SCTG --> LOADER
    FACT --> LOADER
    ENV --> LOADER
    LOADER --> DB

    classDef source fill:#e8f1ff,stroke:#3674c5,color:#142b4a
    classDef script fill:#fff4d6,stroke:#c58b13,color:#44320b
    classDef output fill:#e7f6ec,stroke:#3d995c,color:#173b22
    classDef sensitive fill:#fde8e7,stroke:#c43c35,color:#4b1715
    class RAW,META source
    class BUILD,CLEAN,LOADER script
    class REG,SCTG,FACT,DB output
    class ENV sensitive
```

`inspect_faf_full.py` is an optional side path: it samples five rows from the
large source CSV and writes `inspect_faf_full_output.txt`.

## Quick start

Open PowerShell in this folder. If `python` is not recognized, set the full
path to your Python executable:

```powershell
$python = '.\.venv\Scripts\python.exe'
$env:FAF_ZIP_PATH = 'path\to\FAF5.7.1_2018-2024.zip'
```

### Prepare the CSV files

**Step 1 — Build region and commodity lookups**

```powershell
& $python .\build_faf_dims.py
```

Creates `dim_faf_region.csv` and `dim_sctg.csv` from `FAF5_metadata.xlsx`.

**Step 2 — Filter and aggregate freight data**

```powershell
& $python .\clean_faf_full.py
```

Creates `fact_faf_truck_2018_2023.csv`. The cleaner requires the large source
CSV and both lookup CSVs in this folder. Re-run Steps 1–2 to regenerate the
data outputs.

<details>
<summary>Optional: inspect the source CSV</summary>

```powershell
& $python .\inspect_faf_full.py
```

The report is saved to `inspect_faf_full_output.txt` and overwritten on the
next inspection run.

</details>

## Load into MySQL (optional)

> [!WARNING]
> Loading writes to the database. The loader appends rows; it does not replace
> existing data. A second run may duplicate dimension rows or conflict with
> fact-table primary keys.

1. Make sure these files exist: `dim_faf_region.csv`, `dim_sctg.csv`, and
   `fact_faf_truck_2018_2023.csv`.
2. If the database schema needs preparing, run `fix_faf_schema.sql` in MySQL
   Workbench first.
3. Ensure `db_config.env` is in this folder and contains `DB_HOST`,
   `DB_USER`, `DB_PASSWORD`, `DB_PORT`, and `DB_NAME`.
4. Run the loader:

   ```powershell
   & $python .\load_faf_normalized.py
   ```

> [!CAUTION]
> `fix_faf_schema.sql` drops and recreates `fact_faf`. Do not run it if that
> table contains data you need to keep. Keep `db_config.env` private; never
> share it or commit it to source control.

## File guide

| File | What it is for |
|---|---|
| `FAF5.7.1_2018-2024.csv` | Large raw freight input. |
| `FAF5_metadata.xlsx` | Region and commodity names used to build lookups. |
| `build_faf_dims.py` | Creates the two dimension CSVs. |
| `dim_faf_region.csv` | Region IDs and names. |
| `dim_sctg.csv` | Commodity codes and titles. |
| `clean_faf_full.py` | Filters, aggregates, and validates the freight input. |
| `fact_faf_truck_2018_2023.csv` | Final cleaned measures by destination, commodity, and year. |
| `inspect_faf_full.py` | Optional quick inspection of the raw input. |
| `inspect_faf_full_output.txt` | Most recent inspection report. |
| `fix_faf_schema.sql` | MySQL table setup; drops and recreates `fact_faf`. |
| `load_faf_normalized.py` | Loads generated CSVs into cloud MySQL. |
| `db_config.env` | Private database connection settings. |

## Python packages

| Package | Used for |
|---|---|
| `pandas` | Reading, transforming, and writing CSV data. |
| `openpyxl` | Reading the Excel metadata workbook. |
| `SQLAlchemy`, `python-dotenv`, `PyMySQL` | Connecting to cloud MySQL. |
