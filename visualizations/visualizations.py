from datawrangling import load_tables, loaded_tables
from database import get_data_as_df
import streamlit as st
import plotly.express as px
import pandas as pd                      # ADDED
from pathlib import Path                 # ADDED

ROOT = Path(__file__).resolve().parent.parent   # ADDED

"""
This is where the visualizations will be stored.
It has so far been set up using the streamlit and plotly
libraries. Some same code for that is below.
"""
"""
HOW TO RUN THE DASHBOARD

1. Pull the latest changes from Git (this brings in visualizations.py
   and data.csv).

2. Install the libraries (one time only). In the VS Code terminal:
   python -m pip install streamlit plotly pandas
   [add any others the database code needs, e.g. sqlalchemy]

3. Get the database config file ([name of the JSON file]) from [who].
   It is not in Git because it has the connection details.
   Put it in [folder where it belongs].

4. Open the terminal in the freight-cdl-pipeline folder and run:
   streamlit run visualizations/visualizations.py

5. A browser page opens at http://localhost:8501 showing the charts
   and tables. Press Ctrl+C in the terminal to stop it.

Notes:
- Do NOT use the Play button in VS Code. It won't show the dashboard.
- data.csv (the table from Power BI) lives in the freight-cdl-pipeline
  folder, next to the visualizations folder. Don't move it.
"""
if __name__ == "__main__":
    loaded_table = get_data_as_df("fact_faf")

    st.title("Test Dashboard")
    fig = px.bar(loaded_table, x="year", y="tons_thousand")

    st.plotly_chart(fig)
    st.dataframe(fig)

    summary = pd.read_csv(ROOT / "data.csv")   # ADDED
    st.dataframe(summary)                               # ADDED
