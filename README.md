# Freight + labor analysis pipeline

This repository organizes the data-preparation workflows for the ANLY 615
semester project. The project compares freight activity with labor-market
conditions in trucking and warehousing over time, and prepares data for the
planned Gap Index analysis.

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
├── FAF_BTS/    # FAF freight data preparation and loading
├── QCEW/       # QCEW labor data preparation and loading
└── README.md   # Project overview and repository guide
```

Each data folder has its own README with its workflow, file descriptions,
source details, and run instructions:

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
