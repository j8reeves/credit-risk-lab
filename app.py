"""Credit Risk Lab: the Streamlit app. Run with: streamlit run app.py"""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DATA_DIR = Path(__file__).parent / "data" / "processed"
SOURCE_URL = "https://data.sba.gov/dataset/7a-504-foia"
BLUE = "#338ced"
GRAY = "rgba(128, 128, 128, 0.35)"
MIN_LOANS = 1_000  # smaller groups give unreliable rates
MAX_BARS = 15
SIZE_ORDER = [
    "Up to $50K", "$50K to $150K", "$150K to $350K", "$350K to $1M", "Over $1M",
]


@st.cache_data
def load_table(name):
    return pd.read_csv(DATA_DIR / f"{name}.csv")


def show_chart(figure, height, key):
    figure.update_layout(height=height, margin=dict(l=10, r=40, t=20, b=10), showlegend=False)
    st.plotly_chart(figure, width="stretch", key=key, config={"displayModeBar": False})


def show_headlines(vintages):
    total = vintages.sum(numeric_only=True)
    columns = st.columns(4)
    columns[0].metric("Funded loans analyzed", f"{total['loans'] / 1e6:.2f}M")
    columns[1].metric(
        "5-year default rate",
        f"{total['defaults_5yr'] / total['loans']:.1%}",
        help="Share of loans charged off within 5 years of approval.",
    )
    columns[2].metric(
        "Charged off to date",
        f"{total['charged_off_ever'] / total['loans']:.1%}",
        help="Share of the same loans charged off at any time so far.",
    )
    columns[3].metric(
        "5-year gross loss rate",
        f"{total['loss_dollars_5yr'] / total['approved_dollars']:.1%}",
        help="Dollars charged off within 5 years, before any recoveries, "
        "divided by dollars approved.",
    )


def show_trend(vintages):
    vintages = vintages.assign(rate=vintages["defaults_5yr"] / vintages["loans"])
    peak = vintages.loc[vintages["rate"].idxmax()]

    st.subheader(f"Loans approved in {peak['fiscal_year']:.0f} defaulted most often")
    st.caption("Share of loans charged off within 5 years, by fiscal year of approval")
    figure = go.Figure(
        go.Scatter(
            x=vintages["fiscal_year"],
            y=vintages["rate"],
            customdata=vintages["loans"],
            mode="lines",
            line=dict(color=BLUE, width=2),
            hovertemplate="%{y:.1%} of %{customdata:,} loans<extra></extra>",
        )
    )
    figure.add_annotation(
        x=peak["fiscal_year"], y=peak["rate"], text=f"{peak['rate']:.1%}",
        showarrow=False, yshift=12,
    )
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(showgrid=False)
    figure.update_yaxes(tickformat=".0%", range=[0, peak["rate"] * 1.15])
    show_chart(figure, 340, "trend")


def show_curves(curves):
    st.subheader("How quickly each year's loans went bad")
    years = sorted(curves["fiscal_year"].unique(), reverse=True)
    chosen = st.selectbox("Highlight a fiscal year", years, index=years.index(2007))
    st.caption(
        f"Cumulative share of loans charged off. Blue is {chosen}; gray lines are the other years."
    )

    curves = curves.assign(rate=curves["defaults"] / curves["loans"])
    figure = go.Figure()
    for year, vintage in curves.groupby("fiscal_year"):
        if year != chosen:
            figure.add_scatter(
                x=vintage["years_since_approval"], y=vintage["rate"],
                mode="lines", line=dict(color=GRAY, width=1), hoverinfo="skip",
            )
    vintage = curves[curves["fiscal_year"] == chosen]
    figure.add_scatter(
        x=vintage["years_since_approval"], y=vintage["rate"],
        mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=8),
        hovertemplate=f"{chosen} loans, year %{{x}}: %{{y:.1%}}<extra></extra>",
    )
    figure.update_xaxes(title="Years since approval", dtick=1, showgrid=False)
    figure.update_yaxes(tickformat=".0%", rangemode="tozero")
    show_chart(figure, 360, "curves")


def show_breakdown(segments):
    st.subheader("Where the risk is")
    first, last = int(segments["fiscal_year"].min()), int(segments["fiscal_year"].max())
    left, right = st.columns(2)
    dimension = left.selectbox("Compare by", ["Industry", "State", "Loan size", "Loan type"])
    start, end = right.slider("Fiscal years approved", first, last, (2010, last))

    chosen = segments[
        (segments["dimension"] == dimension) & segments["fiscal_year"].between(start, end)
    ]
    table = chosen.groupby("category", as_index=False)[
        ["loans", "defaults_5yr", "approved_dollars", "loss_dollars_5yr"]
    ].sum()
    average = table["defaults_5yr"].sum() / table["loans"].sum()
    table["rate"] = table["defaults_5yr"] / table["loans"]
    table["loss_rate"] = table["loss_dollars_5yr"] / table["approved_dollars"]
    table = table[table["loans"] >= MIN_LOANS].sort_values("rate", ascending=False)
    if dimension == "Loan size":
        table = table.set_index("category").reindex(SIZE_ORDER).dropna().reset_index()

    bars = table.head(MAX_BARS)
    note = f"The {MAX_BARS} highest are charted; all are in the table. " if len(table) > MAX_BARS else ""
    st.caption(
        f"5-year default rate. The average is {average:.1%}. {note}"
        f"Groups with fewer than {MIN_LOANS:,} loans are left out."
    )
    if dimension == "Industry" and start <= 2000:
        st.info("About half of loans approved before 2001 have no industry code.")

    figure = go.Figure(
        go.Bar(
            x=bars["rate"], y=bars["category"], orientation="h",
            customdata=bars["loans"], text=bars["rate"], texttemplate="%{x:.1%}",
            textposition="outside", cliponaxis=False,
            marker=dict(color=BLUE, cornerradius=4), width=0.65,
            hovertemplate="%{y}: %{x:.1%} of %{customdata:,} loans<extra></extra>",
        )
    )
    figure.update_xaxes(visible=False, rangemode="tozero")
    figure.update_yaxes(autorange="reversed")
    show_chart(figure, 60 + 32 * len(bars), "breakdown")

    with st.expander("See the numbers"):
        st.dataframe(
            table[["category", "loans", "defaults_5yr", "rate", "loss_rate"]],
            hide_index=True,
            column_config={
                "category": dimension,
                "loans": st.column_config.NumberColumn("Loans", format="localized"),
                "defaults_5yr": st.column_config.NumberColumn("Defaults", format="localized"),
                "rate": st.column_config.NumberColumn("5-year default rate", format="percent"),
                "loss_rate": st.column_config.NumberColumn("5-year gross loss rate", format="percent"),
            },
        )


def show_method(vintages):
    as_of = pd.to_datetime(vintages["as_of"].iloc[0])
    with st.expander("How this is measured"):
        st.markdown(
            f"""
- **Default** means the loan was charged off within 5 years of approval. Banks usually
  count a loan as defaulted at 90 or more days past due, but the SBA does not publish
  missed payments. Charge-offs come later, so these rates show recognized losses.
- **Vintage analysis** groups loans by the fiscal year they were approved (October to
  September). Only years with a full 5 years of history are compared, so recent loans do
  not look safer just because they are new.
- **Left out:** cancelled loans, loans not yet paid out, and exact duplicate rows.
- **These are patterns, not causes.** For example, industries also differ in loan size.

Source: [SBA 7(a) and 504 FOIA data]({SOURCE_URL}), as of {as_of:%B} {as_of.day}, {as_of.year}.
This site is not affiliated with the SBA.
"""
        )


st.set_page_config(page_title="Credit Risk Lab", layout="wide")
st.title("Credit Risk Lab")

loans_tab, company_tab, cycle_tab = st.tabs(
    ["Small Business Loans", "Company Credit Snapshot", "Credit Cycle Monitor"]
)

with loans_tab:
    vintage_table = load_table("sba_vintages")
    st.markdown(
        "How often do SBA 7(a) small business loans default, and which ones? Covers loans "
        f"approved in fiscal years {vintage_table['fiscal_year'].min()} to "
        f"{vintage_table['fiscal_year'].max()}."
    )
    show_headlines(vintage_table)
    show_trend(vintage_table)
    show_curves(load_table("sba_curves"))
    show_breakdown(load_table("sba_segments"))
    show_method(vintage_table)

with company_tab:
    st.caption("Planned: company credit measures from SEC EDGAR filings.")

with cycle_tab:
    st.caption("Planned: credit cycle indicators from FRED economic data.")
