# County-to-FAF region crosswalk

This folder builds a documented county-to-FAF5-region crosswalk and can load
its two database key columns into the existing MySQL bridge table.

## Inputs and output

| File | Purpose |
|---|---|
| `list1_2023.xlsx` | Census CBSA/CSA delineations for states other than Connecticut. |
| `list1_2020.xls` | Pre-2022 Census delineations for Connecticut's legacy counties. |
| `CFS-area-code-FAF5-zone-id.xlsx` | BTS CFS-area-to-FAF-region lookup. |
| `../QCEW/dim_county.csv` | QCEW county universe and FIPS identifiers. |
| `xwalk_region_county.csv` | Generated mapping, including match type and descriptive audit columns. |

The Census file alone omits counties outside CBSAs, so the builder starts
from the QCEW county dimension. It matches by CBSA, then CSA, then the
state's CFS remainder area. Puerto Rico, the U.S. Virgin Islands, and
synthetic "Unknown Or Undefined" QCEW areas are excluded. Warren County,
New Jersey (FIPS `34041`), has a documented manual override to FAF region
`429`.

Connecticut's QCEW data for 2018–2023 uses the eight legacy counties, while
the 2023 Census file uses nine planning regions. Since those geographies are
not strictly nested, the builder uses Connecticut's March 2020 delineations
to match the QCEW geography for the study period. This is a vintage-based
county assignment, not a town-level allocation.

## Build the crosswalk

From the repository root in PowerShell, install the builder and loader
dependencies:

```powershell
python -m pip install -r .\CrossWalk\requirements.txt
```

Then generate the CSV:

```powershell
python .\CrossWalk\build_region_crosswalk.py
```

Use the same Python executable for installation and execution. If `python`
is not the desired interpreter, substitute its full path in both commands.
The builder validates complete in-scope coverage and unique county mappings
before writing `xwalk_region_county.csv`.

## Load into MySQL (optional)

The loader expects the existing `xwalk_region_county` table from
`QCEW/schema_mysql.sql`, plus already-loaded `dim_county` and
`dim_faf_region` dimension tables. It reads `aiven_config.env` from this
folder with `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME`.
Keep that credential file private; it is excluded from Git.

> [!CAUTION]
> The loader replaces all rows in `xwalk_region_county` on success. Before
> running it, verify the target database and back up any existing table data.
> It checks CSV coverage, foreign-key values, table columns, and the InnoDB
> storage engine before performing the transactional refresh.

Run it from the repository root:

```powershell
python .\CrossWalk\load_xwalk_region_county.py
```

The requirements file includes SQLAlchemy, PyMySQL, and python-dotenv for the
optional database loader.
