from datawrangling import load_tables, loaded_tables
from database import get_data_as_df
import streamlit as st
import plotly.express as px

"""
This is where the visualizations will be stored.
It has so far been set up using the streamlit and plotly
libraries. Some same code for that is below.
"""

if __name__ == "__main__":
    loaded_table = get_data_as_df("fact_faf")

    st.title("Test Dashboard")
    fig = px.bar(loaded_table, x="year", y="tons_thousand")

    st.plotly_chart(fig)
    st.dataframe(fig)
