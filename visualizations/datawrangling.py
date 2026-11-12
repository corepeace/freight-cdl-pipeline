from database import get_data_as_df
import pandas as pd

tables = [
    "dim_county",
    "dim_faf_region",
    "dim_mode",
    "dim_naics",
    "dim_sctg",
    "fact_faf",
    "fact_qcew",
    "xwalk_region_county"
]


loaded_tables = {}
def load_tables():
    for table in tables:
        print("--------------------------------")
        print("Loading data from table:", table)

        loaded_tables[table] = get_data_as_df(table)
        
        print("--------------------------------")
        print("Done! Displaying top 5 rows:")
        print(loaded_tables[table].head(n=5))


if __name__ == "__main__":
    load_tables()
    # From here, you can access the dataframes stored in the loaded_tables dict
    # for example: try print(loaded_tables["dim_mode"].head(n=5)) 
    print(loaded_tables["dim_mode"].head(n=5))
