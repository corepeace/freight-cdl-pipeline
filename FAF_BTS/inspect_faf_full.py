"""
inspect_faf_full.py
------------------------------------------------------------
Quickly peeks at the full FAF5.7.1 regional CSV WITHOUT loading the
whole 600+MB file into memory. Prints the column names and the first
few rows so the real structure can be confirmed before writing the
full filtering/cleaning script. The inspection output is saved to
inspect_faf_full_output.txt in this folder.

Edit FILENAME below to match exactly what the file is called after
you unzip it (check your folder -- it may not be exactly this).

Run:
    python inspect_faf_full.py
------------------------------------------------------------
"""

import os
from contextlib import redirect_stdout
import pandas as pd

# <-- edit this if your unzipped file has a different name
FILENAME = "FAF5.7.1_2018-2024.csv"

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(HERE, "inspect_faf_full_output.txt")


def main():
    """Inspect the input CSV and write the printed results to a text file."""
    path = os.path.join(HERE, FILENAME)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as output:
        with redirect_stdout(output):
            if not os.path.exists(path):
                print(f"Could not find '{FILENAME}' in this folder.")
                print("Files actually in this folder:")
                for filename in os.listdir(HERE):
                    print(" ", filename)
                raise SystemExit(1)

            # Read only five rows to inspect the file without loading it all.
            df = pd.read_csv(path, nrows=5)

            print(
                f"File size on disk: "
                f"{os.path.getsize(path) / (1024**2):.1f} MB"
            )
            print(f"\nColumn count: {len(df.columns)}")
            print("\nColumn names:")
            for column in df.columns:
                print(" ", column)

            print("\nFirst 5 rows:")
            print(df.to_string())

            print(
                "\nColumn dtypes (from these first 5 rows -- "
                "full file may differ):"
            )
            print(df.dtypes)

    print(f"Inspection output saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
