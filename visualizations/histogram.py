"""Histogram scaffold for truck freight volume across U.S. freight regions.

FAF (Freight Analysis Framework) is a U.S. freight dataset that reports
estimated shipments by region, year, commodity, and transportation mode.
Here, inbound tonnage means truck freight delivered to each destination
region. The prepared data reports tonnage in thousands of tons.
"""

import plotly.express as px
import streamlit as st

from database import get_data_as_df


def main():
    st.title("Inbound Truck Tonnage by FAF Region")
    st.write(
        "FAF (Freight Analysis Framework) divides the U.S. into regions and "
        "estimates freight shipments between them. This chart will show the "
        "truck freight delivered to each region in 2023. Tonnage is measured "
        "in thousands of tons."
    )
    st.caption(
        "Business question: How is 2023 inbound truck tonnage distributed "
        "across FAF regions, and does it show a long tail of high-volume regions?"
    )

    # TODO: Load fact_faf and sum tons_thousand across commodities by dms_dest
    # for 2023, excluding preliminary records.
    # TODO: Draw a histogram of the resulting regional totals and label the
    # x-axis in thousand tons.


if __name__ == "__main__":
    main()
