import json
from pathlib import Path
from sqlalchemy import create_engine, URL, text
import pandas as pd

"""
This file should be a fully-functioning database connection codebase.
Other modules in this folder will call the get_data_as_df function,
which will allow for the manipulation of data there.
"""

# Load Credentials from JSON file
credentials_path = Path(__file__).resolve().parent / "credentials.json"

with open(credentials_path, "r", encoding="utf-8") as file:
    credentials = json.load(file)

# Build connection URL
url = URL.create(
    drivername="mysql+pymysql",
    username=credentials["Username"],
    password=credentials["Password"],
    host=credentials["Host"],
    port=credentials["Port"],
    database=credentials["Database"]
)

# Create the connection engine
engine = create_engine(url, pool_pre_ping=True)

# Test connection
# if __name__ == "__main__":
#     with engine.connect() as connection:
#         result = connection.execute(text("SELECT VERSION()"))
#         print("MySQL version", result.scalar())


def get_data_as_df(tablename, whereclause=""):
    """
    Is passed a table name, which is fed to a basic
    SELECT *
    sql query. Returns the data in that query as a dataframe
    """

    query = f"SELECT * FROM {tablename} {whereclause}"

    with engine.connect() as connection:
        df = pd.read_sql(
            query,
            connection
        )
        return df


if __name__ == "__main__":
    print(get_data_as_df("dim_county"))
