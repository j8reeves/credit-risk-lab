"""Credit Risk Lab: the Streamlit app. Run with: streamlit run app.py"""

import streamlit as st

st.set_page_config(page_title="Credit Risk Lab", layout="wide")

st.title("Credit Risk Lab")

loans_tab, company_tab, cycle_tab = st.tabs(
    ["Small Business Loans", "Company Credit Snapshot", "Credit Cycle Monitor"]
)

with loans_tab:
    st.caption("Coming soon.")

with company_tab:
    st.caption("Coming soon.")

with cycle_tab:
    st.caption("Coming soon.")
