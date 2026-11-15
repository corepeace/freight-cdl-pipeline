"""Boxplot scaffold for annual truck freight volume across U.S. freight regions.

FAF (Freight Analysis Framework) is a U.S. freight dataset that reports
estimated shipments by region, year, commodity, and transportation mode.
Here, inbound tonnage means truck freight delivered to each destination
region. The prepared data reports tonnage in thousands of tons.
"""

import plotly.express as px
import streamlit as st

from database import get_data_as_df


def main():
    st.title("Regional Inbound Truck Tonnage, 2018–2023")
    st.write(
        "FAF (Freight Analysis Framework) divides the U.S. into regions and "
        "estimates freight shipments between them. Each box will summarize "
        "the truck freight delivered to regions in one year. Tonnage is "
        "measured in thousands of tons."
    )
    st.caption(
        "Business question: How did the distribution of inbound truck tonnage "
        "across FAF regions change from 2018 to 2023, including its median, "
        "spread, and outliers?"
    )

    # TODO: Load fact_faf and sum tons_thousand across commodities by
    # destination region (dms_dest) and year, excluding preliminary records.
    # TODO: Draw one box per year using regional totals; label the y-axis in
    # thousand tons.


if __name__ == "__main__":
    main()
