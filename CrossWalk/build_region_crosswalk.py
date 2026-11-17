"""
Build the QCEW county-to-FAF5 crosswalk:
    county FIPS -> CBSA/CSA -> CFS area -> FAF5 region

Inputs beside this script:
  - list1_2023.xlsx   (Census CBSA/CSA delineation, Jul 2023 -- all
                       states except CT)
  - list1_2020.xls    (Census CBSA/CSA delineation, Mar 2020 --
                       Connecticut only)
  - CFS-area-code-FAF5-zone-id.xlsx

Input from the project root:
  - QCEW/dim_county.csv

The Census delineation file contains only counties assigned to a CBSA. The
QCEW county dimension supplies the full county universe; counties without a
CBSA/CSA assignment fall back to their state's CFS remainder area when one
exists. Puerto Rico, the U.S. Virgin Islands, and QCEW's synthetic
"Unknown Or Undefined" areas are excluded.

Connecticut geography vintage: Connecticut moved from eight legacy counties
to nine county-equivalent planning regions on June 6, 2022, but BLS did not
begin reporting QCEW data for Connecticut by planning region until the 2024
Q1 release -- so QCEW's county-level Connecticut data (and therefore
dim_county.csv) uses the legacy eight-county geography for our entire
2018-2023 window. The legacy counties and the new planning regions are not
strictly nested (towns were reassigned across the old county lines), so no
exact county-level crosswalk exists between them; rather than allocate, CT's
CBSA/CSA assignments are sourced from the Census Bureau's March 2020
delineation file -- the most recent vintage published before the 2022
change, and a match for the county geography QCEW itself uses for the study
period. All other states use the July 2023 delineation file.

The CFSMA code is not a single consistent code type:
  - For a single-CBSA CFS area, CFSMA is the CBSA code.
  - For a multi-CBSA CFS area, CFSMA is the CSA code.
  - CFSMA 99999 identifies a state's remainder area.

Matches are attempted in this order: CBSA, CSA, then state remainder.
Warren County, NJ (34041) has a documented manual override to FAF 429 because
its PA-anchored CBSA has no NJ CFS area and NJ has no remainder row.

Output, written beside this script:
  - xwalk_region_county.csv
"""

from pathlib import Path

import pandas as pd


# Anchor paths to this file so it works from any current working directory.
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
CBSA_INPUT = SCRIPT_DIR / "list1_2023.xlsx"
CT_CBSA_INPUT = SCRIPT_DIR / "list1_2020.xls"
CT_STATE_FIPS = "09"
CFS_INPUT = SCRIPT_DIR / "CFS-area-code-FAF5-zone-id.xlsx"
COUNTY_INPUT = PROJECT_DIR / "QCEW" / "dim_county.csv"
OUTPUT_FILE = SCRIPT_DIR / "xwalk_region_county.csv"

MANUAL_OVERRIDES = {
    # Warren County is assigned to the nearby PA FAF area because its NJ CBSA
    # has no matching CFS area and New Jersey has no remainder area.
    "34041": {
        "faf_region_id": "429",
        "cfs_area_name": (
            "Remainder of Pennsylvania (manual: home CBSA is PA-anchored, "
            "NJ has no remainder row)"
        ),
    },
}


def load_cbsa_assignments(path):
    """Parse Census list1 into county FIPS, CBSA, and CSA codes."""
    # The 2020 Connecticut workbook is an older .xls file; the 2023 workbook
    # uses .xlsx. Pick the matching Excel reader based on the file extension.
    engine = "calamine" if path.suffix.lower() == ".xls" else "openpyxl"
    # Census list1 workbooks have two informational rows before the column
    # names.
    cbsa = pd.read_excel(path, header=2, engine=engine)
    # Keep county records only; the workbook may also contain non-county rows.
    cbsa = cbsa[cbsa["FIPS State Code"].notna()].copy()

    # Excel can interpret FIPS codes as numbers and drop leading zeros.
    # Convert them back to fixed-width strings before combining state + county.
    cbsa["state_fips"] = (
        pd.to_numeric(cbsa["FIPS State Code"], errors="raise")
        .astype(int)
        .astype(str)
        .str.zfill(2)
    )
    county_fips_part = (
        pd.to_numeric(cbsa["FIPS County Code"], errors="raise")
        .astype(int)
        .astype(str)
        .str.zfill(3)
    )
    cbsa["county_fips"] = cbsa["state_fips"] + county_fips_part

    # Keep the Census area codes as strings so they can be joined to the
    # similarly normalized codes in the CFS lookup.
    cbsa["cbsa_code"] = (
        pd.to_numeric(
            cbsa["CBSA Code"],
            errors="raise").astype(int).astype(str)
    )
    # A county may have no CSA; preserve that as None rather than the text
    # "nan".
    csa_codes = pd.to_numeric(cbsa["CSA Code"], errors="coerce")
    cbsa["csa_code_str"] = csa_codes.map(
        lambda code: str(int(code)) if pd.notna(code) else None
    )
    return cbsa[["county_fips", "state_fips",
                 "cbsa_code", "csa_code_str"]].copy()


def main():
    # Load Census county-to-CBSA/CSA assignments: 2023 vintage for every state
    # except Connecticut, 2020 vintage (legacy 8 counties) for Connecticut.
    assignments_2023 = load_cbsa_assignments(CBSA_INPUT)
    assignments_2023 = assignments_2023[assignments_2023["state_fips"]
                                        != CT_STATE_FIPS]

    assignments_2020 = load_cbsa_assignments(CT_CBSA_INPUT)
    assignments_ct = assignments_2020[assignments_2020["state_fips"]
                                      == CT_STATE_FIPS]

    # Combine the state-specific vintages and keep only fields needed for
    # matching.
    census_counties = pd.concat(
        [assignments_2023, assignments_ct], ignore_index=True
    )[["county_fips", "cbsa_code", "csa_code_str"]]

    # No county should appear more than once in the combined Census
    # assignments.
    if census_counties["county_fips"].duplicated().any():
        duplicates = census_counties.loc[
            census_counties["county_fips"].duplicated(
                keep=False), "county_fips"
        ].unique()
        raise ValueError(
            f"Duplicate county FIPS codes in Census input: {duplicates}")
    print(
        f"Census CBSA file: {len(census_counties)} counties with CBSA "
        f"assignments ({len(assignments_ct)} from the 2020 vintage, "
        "Connecticut only)"
    )

    # Use the project county dimension as the full county list, including rural
    # counties that do not appear in the Census CBSA/CSA workbook.
    county_dim = pd.read_csv(COUNTY_INPUT, dtype={"area_fips": str})
    required_county_columns = {"area_fips", "area_title", "state_name"}
    missing_columns = required_county_columns.difference(county_dim.columns)
    if missing_columns:
        raise ValueError(
            f"Missing columns in {COUNTY_INPUT.name}: "
            f"{sorted(missing_columns)}"
        )
    county_dim["area_fips"] = county_dim["area_fips"].str.strip()
    valid_fips = county_dim["area_fips"].str.fullmatch(r"\d{5}", na=False)
    if not valid_fips.all():
        invalid = county_dim.loc[~valid_fips, "area_fips"].tolist()
        raise ValueError(
            f"Invalid county FIPS codes in {COUNTY_INPUT.name}: {invalid}"
        )
    if county_dim["area_fips"].duplicated().any():
        raise ValueError(f"Duplicate county FIPS codes in {COUNTY_INPUT.name}")

    # These territories and synthetic unknown-area rows are outside this
    # county-level study's scope.
    territory_mask = county_dim["state_name"].isin(
        ["Puerto Rico", "Virgin Islands"])
    unknown_mask = county_dim["area_title"].str.match(
        r"(?i)^unknown or undefined(?:,|$)", na=False
    ) & ~territory_mask
    excluded_territory_count = int(territory_mask.sum())
    excluded_unknown_count = int(unknown_mask.sum())
    county_base = county_dim.loc[~(territory_mask | unknown_mask)].copy()
    county_base = county_base.rename(
        columns={"area_fips": "county_fips", "area_title": "county_name"}
    )
    county_base["state_fips"] = county_base["county_fips"].str[:2]
    # Remove the state suffix from names such as "Autauga County, AL".
    county_base["county_name"] = county_base["county_name"].str.replace(
        r",\s*[^,]+$", "", regex=True
    )
    county_base = county_base.merge(
        census_counties,
        on="county_fips",
        # Keep counties without CBSA/CSA assignments so they can still be
        # matched to a state remainder area below.
        how="left",
        validate="one_to_one",
    )
    print(
        f"QCEW counties: {len(county_base)} in scope; excluded "
        f"{excluded_territory_count} Puerto Rico/U.S. Virgin Islands rows and "
        f"{excluded_unknown_count} synthetic unknown-area rows"
    )

    # Load the BTS lookup that connects each state/CFS area to a FAF region.
    cfs = pd.read_excel(CFS_INPUT, engine="openpyxl")
    # Normalize codes to strings for reliable matching and preserve leading
    # zeros in state and FAF identifiers.
    cfs["state_fips"] = (
        pd.to_numeric(cfs["STFIPS"], errors="raise")
        .astype(int)
        .astype(str)
        .str.zfill(2)
    )
    cfs["cfsma_str"] = (
        pd.to_numeric(cfs["CFSMA"], errors="raise").astype(int).astype(str)
    )
    cfs["faf_region_id"] = (
        pd.to_numeric(cfs["FAF"], errors="raise")
        .astype(int)
        .astype(str)
        .str.zfill(3)
    )
    cfs_clean = cfs[
        ["state_fips", "cfsma_str", "faf_region_id", "CFSAREANAM", "SHORTNAME"]
    ].rename(
        columns={"CFSAREANAM": "cfs_area_name", "SHORTNAME": "cfs_area_short"}
    )
    cfs_keys = ["state_fips", "cfsma_str"]
    # A duplicated key would make one county match multiple FAF regions.
    if cfs_clean.duplicated(cfs_keys).any():
        duplicates = cfs_clean.loc[
            cfs_clean.duplicated(cfs_keys, keep=False), cfs_keys
        ].drop_duplicates()
        raise ValueError(
            f"Duplicate state/CFSMA keys in BTS input:\n{duplicates}")
    print(f"BTS CFS lookup: {len(cfs_clean)} CFS-area rows loaded")

    # Match in priority order: CBSA first, then CSA, then state remainder.
    # Remove matches after each tier so no county can be assigned twice.
    remaining = county_base.copy()
    matched_frames = []

    # Tier 1: a single-CBSA CFS area is the most specific match.
    tier1 = remaining.merge(
        cfs_clean,
        left_on=["state_fips", "cbsa_code"],
        right_on=["state_fips", "cfsma_str"],
        how="inner",
        validate="many_to_one",
    )
    tier1["match_type"] = "cbsa"
    matched_frames.append(tier1)
    remaining = remaining[~remaining["county_fips"].isin(tier1["county_fips"])]

    # Tier 2: use a CSA for counties in multi-CBSA combined areas.
    remaining_csa = remaining[remaining["csa_code_str"].notna()].copy()
    tier2 = remaining_csa.merge(
        cfs_clean,
        left_on=["state_fips", "csa_code_str"],
        right_on=["state_fips", "cfsma_str"],
        how="inner",
        validate="many_to_one",
    )
    tier2["match_type"] = "csa"
    matched_frames.append(tier2)
    remaining = remaining[~remaining["county_fips"].isin(tier2["county_fips"])]

    # Tier 3: CFSMA 99999 represents the state's remainder area.
    remainder_lookup = cfs_clean[cfs_clean["cfsma_str"] == "99999"]
    tier3 = remaining.merge(
        remainder_lookup,
        on="state_fips",
        how="inner",
        validate="many_to_one",
    )
    tier3["match_type"] = "remainder"
    matched_frames.append(tier3)
    remaining = remaining[~remaining["county_fips"].isin(tier3["county_fips"])]

    # Collect successful matches from all three tiers into one table.
    xwalk = pd.concat(matched_frames, ignore_index=True, sort=False)

    # Apply documented exceptions as replacements, never as duplicate rows.
    for fips, values in MANUAL_OVERRIDES.items():
        # Fail if the expected county is missing or appears more than once.
        override_county = county_base[county_base["county_fips"] == fips]
        if len(override_county) != 1:
            raise ValueError(
                f"Manual override county {fips} must occur exactly once in "
                f"{COUNTY_INPUT.name}; found {len(override_county)}"
            )
        xwalk = xwalk[xwalk["county_fips"] != fips]
        override = override_county.copy()
        override["faf_region_id"] = values["faf_region_id"]
        override["cfs_area_name"] = values["cfs_area_name"]
        override["cfs_area_short"] = pd.NA
        override["match_type"] = "manual_override"
        xwalk = pd.concat([xwalk, override], ignore_index=True, sort=False)
        remaining = remaining[remaining["county_fips"] != fips]

    # Report coverage and uniqueness before deciding whether the output is safe
    # to write.
    print()
    print("=== VALIDATION ===")
    print(f"QCEW counties in scope:              {len(county_base)}")
    print(
        f"Counties matched to a FAF region:    "
        f"{xwalk['county_fips'].nunique()}"
    )
    print(f"Counties with no match:              {len(remaining)}")
    if not remaining.empty:
        print(remaining[["county_fips", "county_name",
              "state_name"]].to_string(index=False))

    duplicates = xwalk[xwalk.duplicated(subset=["county_fips"], keep=False)]
    print(
        f"Counties matched more than once:     "
        f"{duplicates['county_fips'].nunique()}"
    )
    if not duplicates.empty:
        print(
            duplicates[
                ["county_fips", "county_name", "state_name",
                    "faf_region_id", "match_type"]
            ].to_string(index=False)
        )

    print()
    print("Match type breakdown:")
    print(xwalk["match_type"].value_counts())
    print()
    print("Connecticut rows (sanity check):")
    print(
        xwalk[xwalk["county_fips"].str.startswith(CT_STATE_FIPS)][
            ["county_fips",
             "county_name",
             "faf_region_id",
             "cfs_area_name",
             "match_type"]
        ].sort_values("county_fips").to_string(index=False)
    )

    if not remaining.empty:
        raise ValueError(
            "Unmatched in-scope counties remain; crosswalk was not written.")
    if not duplicates.empty:
        raise ValueError(
            "Duplicate county mappings found; crosswalk was not written.")
    if xwalk["county_fips"].nunique() != len(county_base):
        raise ValueError(
            "Crosswalk coverage does not match the in-scope county count.")

    final = (
        xwalk[
            [
                "county_fips",
                "county_name",
                "state_name",
                "faf_region_id",
                "cfs_area_name",
                "match_type",
            ]
        ]
        .rename(columns={"county_fips": "area_fips"})
        .sort_values("area_fips")
        .reset_index(drop=True)
    )
    # Write only after all checks pass, so an incomplete crosswalk is not
    # saved.
    final.to_csv(OUTPUT_FILE, index=False)
    print()
    print(f"Saved: {OUTPUT_FILE} ({len(final)} rows)")


if __name__ == "__main__":
    main()
