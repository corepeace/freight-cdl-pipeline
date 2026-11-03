# Freight + labor analysis pipeline

This repository contains a reproducible analytics pipeline for connecting
regional freight activity with labor-market conditions in trucking and
warehousing. It integrates freight-flow and employment data, standardizes
them across time, and maps county-level labor measures to freight regions.
The resulting data can help analysts identify geographic and industry gaps
between freight demand and workforce capacity to inform operational planning,
workforce investment, and regional strategy.

## Project data

- **FAF** measures freight flows, including truck tonnage and value by
  destination region and commodity.
- **QCEW** measures county-level establishments, employment, and wages for
  private-sector trucking (NAICS 484) and warehousing (NAICS 493).
- Both prepared datasets cover **2018–2023**. FAF regions and QCEW counties
  are different geographic units; geographic comparisons require a
  documented crosswalk or aggregation method.

## Repository layout

```text
freight-cdl-pipeline/
├── CrossWalk/  # county-to-FAF region crosswalk builder and source workbooks
├── FAF_BTS/    # FAF freight data preparation and loading
├── QCEW/       # QCEW labor data preparation and loading
└── README.md   # Project overview and repository guide
```

## County-to-FAF crosswalk

Install the crosswalk dependencies with
`python -m pip install -r .\CrossWalk\requirements.txt`, then, after building
`QCEW/dim_county.csv`, run
`python .\CrossWalk\build_region_crosswalk.py` from the repository root.
Use the same Python executable for installation and execution. The Census
inputs include both `.xlsx` and legacy `.xls` workbooks, so the script uses
`openpyxl` and `python-calamine` respectively.
The script uses the Census and BTS workbooks in `CrossWalk/`, writes
`CrossWalk/xwalk_region_county.csv`, and validates that each in-scope QCEW
county has exactly one FAF region. Puerto Rico, the U.S. Virgin Islands, and
QCEW's synthetic unknown-area rows are excluded. The output's `area_fips` and
`faf_region_id` columns align with the bridge-table keys in
`QCEW/schema_mysql.sql`; the other columns document the mapping. The `.xls`
Connecticut delineation uses pandas' `calamine` engine; `.xlsx` files use
`openpyxl`.

Each data folder has its own README with its workflow, file descriptions,
source details, and run instructions:

- [CrossWalk/README.md](./CrossWalk/README.md)
- [FAF_BTS/README.md](./FAF_BTS/README.md)
- [QCEW/README.md](./QCEW/README.md)

## Safe handling and data availability

- Local database credential files (`aiven_config.env`) are excluded. Never
  commit passwords, tokens, or other secrets.
- Large raw QCEW and FAF extracts are excluded from Git because some exceed
  GitHub's 100 MB per-file limit. Keep the raw files locally when running the
  corresponding preparation scripts.
- Processed, smaller CSV outputs and the lookup tables are included for
  reproducibility and inspection.
- BLS QCEW source URL patterns are embedded in `QCEW/clean_qcew.py`.

See each folder's README for exact inputs, download links, and instructions.
