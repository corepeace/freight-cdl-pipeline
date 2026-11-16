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

## What the input columns mean

The source spreadsheets contain more columns than the builder needs. The
tables below explain every column in the Census and BTS workbooks and indicate
which columns the builder reads.

### Census CBSA/CSA workbooks

`list1_2023.xlsx` and `list1_2020.xls` have the same columns. The builder uses
the four FIPS/area-code columns to identify each county and its statistical
areas; the other columns are available as descriptive information.

| Column | Meaning | Read by builder? |
|---|---|---|
| `CBSA Code` | Code for the county's Core Based Statistical Area (CBSA), either a metropolitan or micropolitan area. | Yes; first matching tier. |
| `Metropolitan Division Code` | Code for a metropolitan division within some large metropolitan areas. | No. |
| `CSA Code` | Code for a Combined Statistical Area (CSA), where the county belongs to one. Blank when it has no CSA assignment. | Yes; second matching tier. |
| `CBSA Title` | Name of the CBSA. | No. |
| `Metropolitan/Micropolitan Statistical Area` | Indicates whether the CBSA is metropolitan or micropolitan. | No. |
| `Metropolitan Division Title` | Name of the metropolitan division, when applicable. | No. |
| `CSA Title` | Name of the CSA, when applicable. | No. |
| `County/County Equivalent` | County or county-equivalent name in the Census file. | No; output names come from the QCEW county dimension. |
| `State Name` | State name in the Census file. | No; state FIPS is used for matching. |
| `FIPS State Code` | Numeric state FIPS code. The builder formats it as a two-character string. | Yes. |
| `FIPS County Code` | Numeric county FIPS component. The builder formats it as three characters and appends it to the state FIPS. | Yes. |
| `Central/Outlying County` | Indicates whether a county is central or outlying within its CBSA. | No. |

### BTS CFS-area-to-FAF lookup

| Column | Meaning | Read by builder? |
|---|---|---|
| `STPOSTAL` | Two-letter state abbreviation. | No. |
| `STFIPS` | Numeric state FIPS code; formatted as two characters and used with `CFSMA` as a lookup key. | Yes. |
| `CFSMA` | Code for a Commodity Flow Survey area. Depending on the row, it represents a CBSA, a CSA, or `99999` for the state's remainder area. | Yes; matched to the Census CBSA/CSA or remainder. |
| `ST_MA` | Combined state-FIPS and CFS-area code, such as `01-142`. | No. |
| `FAF` | FAF5 region identifier assigned to the CFS area; formatted as a three-character code. | Yes; this is the destination region in the crosswalk. |
| `CFSAREANAM` | Full descriptive name of the CFS area. | Yes; included in the output for audit/readability. |
| `SHORTNAME` | Short display name for the CFS area. | Loaded, but not included in the output CSV. |

### QCEW county dimension

| Column | Meaning | How the builder uses it |
|---|---|---|
| `area_fips` | Five-character FIPS identifier for a county or QCEW area. | County key; leading zeros are preserved. |
| `area_title` | QCEW area name, usually a county name with a state suffix. | Supplies the output county name and identifies synthetic "Unknown Or Undefined" rows to exclude. |
| `state_name` | State or territory name associated with the QCEW area. | Excludes Puerto Rico and the U.S. Virgin Islands and is retained in the output. |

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

The output columns are `area_fips` (county key), `county_name`, `state_name`,
`faf_region_id` (assigned FAF5 region), `cfs_area_name` (matched area name),
and `match_type` (`cbsa`, `csa`, `remainder`, or `manual_override`).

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
