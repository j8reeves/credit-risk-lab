"""Credit Risk Lab: the Streamlit app. Run with: streamlit run app.py"""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DATA_DIR = Path(__file__).parent / "data" / "processed"
SOURCE_URL = "https://data.sba.gov/dataset/7a-504-foia"
CODE_URL = "https://github.com/j8reeves/credit-risk-lab"
EMAIL = "reeves.457@osu.edu"
LINKEDIN_URL = "https://www.linkedin.com/in/justinxreeves/"
BLUE = "#338ced"
RECENT_START = 2010  # compare loans approved since the 2008 crisis
MIN_LOANS = 1_000  # leave smaller industries out of the comparison
SMALL_SAMPLE = 50  # widen the risk search below this many loans
MIN_SIMILAR = 30  # widen the lender search below this many loans
TOP_LENDERS = 10
SIZE_ORDER = [
    "Up to $50K", "$50K to $150K", "$150K to $350K", "$350K to $1M", "Over $1M",
]


@st.cache_data
def read_table(path, last_changed):
    """Read a table once. A new last_changed time makes the app read it again."""
    return pd.read_csv(path)


def load_table(name):
    path = DATA_DIR / f"{name}.csv"
    return read_table(path, path.stat().st_mtime_ns)


def show_chart(figure, height, key):
    figure.update_layout(height=height, margin=dict(l=10, r=40, t=20, b=10), showlegend=False)
    st.plotly_chart(figure, width="stretch", key=key, config={"displayModeBar": False})


def show_download(table, name):
    st.download_button(
        "Download CSV", table.round(4).to_csv(index=False), f"{name}.csv", "text/csv", key=name
    )


def pick_loan(table, key):
    """Show the state, industry and loan size inputs, and return the choices."""
    def options(column):
        names = [name for name in table[column].unique() if name != "All"]
        return ["All"] + sorted(name for name in names if "ot reported" not in name)

    left, middle, right = st.columns(3)
    return {
        "State": left.selectbox("State", options("State"), key=f"{key}_state"),
        "Industry": middle.selectbox("Industry", options("Industry"), key=f"{key}_industry"),
        "Loan size": right.selectbox("Loan size", ["All"] + SIZE_ORDER, key=f"{key}_size"),
    }


def find_terms(terms, choices):
    """Return the one row of typical terms for these choices, or None."""
    match = terms[
        (terms["State"] == choices["State"])
        & (terms["Industry"] == choices["Industry"])
        & (terms["Loan size"] == choices["Loan size"])
    ]
    return None if match.empty else match.iloc[0]


def show_find_a_lender(terms, counts, lenders):
    st.subheader("Find SBA lenders for your business")
    choices = pick_loan(terms, "lender")

    # With too few similar loans, ignore industry first, then loan size.
    similar = find_terms(terms, choices)
    widened = []
    for column, label in [("Industry", "all industries"), ("Loan size", "all loan sizes")]:
        if similar is not None and similar["loans"] >= MIN_SIMILAR:
            break
        if choices[column] != "All":
            choices[column] = "All"
            widened.append(label)
            similar = find_terms(terms, choices)
    if widened:
        st.info(f"Limited data for this selection. Results include {' and '.join(widened)}.")
    if similar["loans"] < MIN_SIMILAR:
        st.warning(f"Based on only {similar['loans']} loans. Results may not be representative.")

    years = f"{similar['first_year']} to {similar['last_year']}"
    with st.container(border=True):
        with st.container(horizontal=True):
            st.metric("Typical loan amount", f"${similar['amount']:,.0f}", width=150)
            st.metric(
                "Interest rate", f"{similar['rate']:.2f}%", width=150,
                help="The rate at approval. Many SBA loans have variable rates.",
            )
            st.metric("Loan term", f"{similar['term_months'] / 12:.3g} years", width=150)
            st.metric(
                "SBA guarantee", f"{similar['guaranteed']:.0%}", width=150,
                help="The share of the loan the SBA guarantees to the lender. "
                "The borrower is still responsible for the full balance.",
            )
        st.caption(
            f"Median of {similar['loans']:,} similar loans approved in fiscal years {years}"
        )

    matches = counts
    for column, choice in choices.items():
        if choice != "All":
            matches = matches[matches[column] == choice]
    top = (
        matches.groupby("lender_id", as_index=False)["loans"].sum()
        .merge(lenders, on="lender_id")
        .sort_values(["loans", "BankName"], ascending=[False, True])
        .head(TOP_LENDERS)
    )
    top["Based in"] = top["BankCity"] + ", " + top["BankState"]

    st.markdown("#### Most active lenders")
    st.dataframe(
        top[["BankName", "loans", "Based in"]],
        hide_index=True, width="stretch",
        column_config={
            "BankName": st.column_config.TextColumn("Lender", width="medium"),
            "loans": st.column_config.NumberColumn("Loans", format="localized", width="small"),
        },
    )
    st.caption(
        "Ranked by number of similar loans. This is not a recommendation. Loans are listed under "
        "their current holder, which may differ from the original lender. The data covers "
        "approved loans only, so it cannot show approval odds."
    )


def show_lender_profile(lenders, counts, years, vintages):
    st.subheader("Look up a lender")
    labels = lenders["BankName"] + " (" + lenders["BankCity"] + ", " + lenders["BankState"] + ")"
    chosen = st.selectbox("Lender", labels, index=None, placeholder="Type a lender's name")
    if chosen is None:
        st.caption("Includes lenders with SBA 7(a) loans approved in the last 3 fiscal years.")
        return
    lender = lenders[labels == chosen].iloc[0]

    average = vintages["defaults"].sum() / vintages["loans"].sum()
    enough = lender["funded_loans"] >= SMALL_SAMPLE
    with st.container(border=True):
        with st.container(horizontal=True):
            st.metric("Loans, last 3 years", f"{lender['recent_loans']:,}", width=180)
            st.metric("Typical loan amount", f"${lender['typical_amount']:,.0f}", width=180)
            st.metric(
                "Charge-off rate",
                f"{lender['charged_off'] / lender['funded_loans']:.1%}" if enough else "Limited data",
                width=180,
                help="Share of loans written off as a loss within 5 years of approval.",
            )
        first, last = vintages["fiscal_year"].min(), vintages["fiscal_year"].max()
        if enough:
            st.caption(
                f"Charge-off rate is based on {lender['funded_loans']:,} loans approved from "
                f"{first} to {last}. The SBA average is {average:.1%}."
            )
        else:
            st.caption(f"A charge-off rate requires at least {SMALL_SAMPLE} loans from {first} to {last}.")

    st.markdown("#### Loans approved per year")
    own_years = years[years["lender_id"] == lender["lender_id"]]
    figure = go.Figure(
        go.Bar(
            x=own_years["fiscal_year"], y=own_years["loans"],
            marker=dict(color=BLUE, cornerradius=4),
            hovertemplate="%{x}: %{y:,} loans<extra></extra>",
        )
    )
    figure.update_xaxes(
        showgrid=False, tickformat="d", dtick=4,
        range=[years["fiscal_year"].min() - 0.6, years["fiscal_year"].max() + 0.6],
    )
    figure.update_yaxes(tickformat=",d", rangemode="tozero", nticks=6)
    show_chart(figure, 260, "lender_years")

    st.markdown("#### Top industries")
    own_loans = counts[counts["lender_id"] == lender["lender_id"]]
    shares = own_loans.groupby("Industry")["loans"].sum() / own_loans["loans"].sum()
    top = shares.drop("Not reported", errors="ignore").nlargest(5)
    st.markdown("\n".join(f"- {name}: {share:.0%}" for name, share in top.items()))
    st.caption(
        "Share of the lender's loans over the last 3 fiscal years. Lenders serve different "
        "types of businesses, so a higher charge-off rate does not necessarily mean weaker lending."
    )


def show_loan_risk(lookup, vintages, window):
    last_year = vintages["fiscal_year"].max()
    everyone = lookup[lookup["start_year"] == RECENT_START]
    choices = pick_loan(everyone, "risk")

    def find_similar():
        rows = everyone
        for column, choice in choices.items():
            if choice != "All":
                rows = rows[rows[column] == choice]
        return rows

    # With too few similar loans, ignore industry first, then loan size.
    similar = find_similar()
    widened = []
    for column, label in [("Industry", "all industries"), ("Loan size", "all loan sizes")]:
        if similar["loans"].sum() < SMALL_SAMPLE and choices[column] != "All":
            choices[column] = "All"
            widened.append(label)
            similar = find_similar()
    if widened:
        st.info(f"Limited data for this selection. Results include {' and '.join(widened)}.")
    total = similar["loans"].sum()
    if total < SMALL_SAMPLE:
        st.warning(f"Based on only {total} loans. Results may not be representative.")

    yours = similar["defaults"].sum() / total
    average = everyone["defaults"].sum() / everyone["loans"].sum()
    with st.container(border=True):
        with st.container(horizontal=True):
            st.metric("Similar loans", f"{yours:.1%}", width=180)
            st.metric("SBA average", f"{average:.1%}", width=180)
        st.caption(f"Based on {total:,} similar loans approved from {RECENT_START} to {last_year}")
    st.caption(
        "A charge-off means the loan was written off as a loss. Rates for recent years may rise "
        "as more charge-offs are recorded, and COVID-era relief payments likely lowered them."
    )

    show_history(vintages, window)
    show_industries(everyone)


def show_history(vintages, window):
    vintages = vintages.assign(rate=vintages["defaults"] / vintages["loans"])
    peak = vintages.loc[vintages["rate"].idxmax()]

    st.markdown(f"#### Charge-offs peaked for loans approved in {peak['fiscal_year']:.0f}")
    st.caption(f"Share of all SBA 7(a) loans charged off within {window} years, by year approved")
    figure = go.Figure(
        go.Scatter(
            x=vintages["fiscal_year"], y=vintages["rate"],
            mode="lines", line=dict(color=BLUE, width=2),
            hovertemplate="%{y:.1%}<extra></extra>",
        )
    )
    figure.add_annotation(
        x=peak["fiscal_year"], y=peak["rate"], text=f"{peak['rate']:.1%}",
        showarrow=False, yshift=12,
    )
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(showgrid=False)
    figure.update_yaxes(tickformat=".0%", range=[0, peak["rate"] * 1.15])
    show_chart(figure, 300, "history")
    show_download(
        vintages[["fiscal_year", "loans", "defaults", "rate"]].rename(
            columns={"defaults": "charged_off", "rate": "charge_off_rate"}
        ),
        "charge_off_rates_by_year",
    )


def show_industries(everyone):
    table = everyone.groupby("Industry")[["loans", "defaults"]].sum()
    table = table[(table["loans"] >= MIN_LOANS) & (table.index != "Not reported")]
    rates = (table["defaults"] / table["loans"]).sort_values(ascending=False)

    st.markdown("#### Charge-off rates by industry")
    left, right = st.columns(2)
    for column, title, group in [
        (left, "Highest", rates.head(3)),
        (right, "Lowest", rates.tail(3)[::-1]),
    ]:
        lines = [f"- {name}: {rate:.1%}" for name, rate in group.items()]
        column.markdown(f"**{title}**\n" + "\n".join(lines))


def show_about(vintages):
    as_of = pd.to_datetime(vintages["as_of"].iloc[0])
    st.markdown(
        f"""
#### How this is measured
- **Charged off** means the loan was written off as a loss within 2 or 5 years of approval.
- **Vintage analysis** groups loans by the fiscal year they were approved (October to
  September). Only years old enough to have the full 2 or 5 years of
  history are compared.
- **Not included:** cancelled loans, loans not yet paid out, and exact duplicate rows.

#### Limitations
- **Losses are gross.** They do not subtract recoveries or the part the SBA guarantees.

#### Source
[SBA 7(a) and 504 FOIA data]({SOURCE_URL}), as of {as_of:%B} {as_of.day}, {as_of.year}.
This site is not affiliated with the SBA.

Built by Justin Reeves. [View the code]({CODE_URL}).
"""
    )
    with st.container(border=True):
        st.markdown(
            f"""
#### About the builder
Hi, my name is Justin Reeves, and I built this website to gain more insight into historical
trends in the SBA small business loan space. I am always open to connecting with other
people interested in credit, so feel free to reach out below.

**Email:** [{EMAIL}](mailto:{EMAIL})

**LinkedIn:** [linkedin.com/in/justinxreeves]({LINKEDIN_URL})
"""
        )


st.set_page_config(page_title="Credit Risk Lab", layout="centered")
st.title("Credit Risk Lab")
st.caption("Lender, loan, and performance data for SBA 7(a) small business loans")


def load_window(name, window):
    """Load a table and keep only the rows for the chosen window."""
    table = load_table(name)
    return table[table["window_years"] == window]


lender_tab, profile_tab, risk_tab, about_tab = st.tabs(
    ["Find a Lender", "Lender Profile", "Loan Risk", "About"]
)

with lender_tab:
    show_find_a_lender(
        load_table("lender_terms"), load_table("lender_counts"), load_table("lenders")
    )

with profile_tab:
    recent_vintages = load_window("sba_vintages", 5)
    show_lender_profile(
        load_table("lenders"), load_table("lender_counts"), load_table("lender_years"),
        recent_vintages[recent_vintages["fiscal_year"] >= RECENT_START],
    )

with risk_tab:
    st.subheader("Charge-off rates for similar loans")
    window = st.radio(
        "Time since approval",
        [2, 5],
        index=1,
        format_func=lambda years: f"Within {years} years",
        horizontal=True,
        label_visibility="collapsed",
    )
    vintage_table = load_window("sba_vintages", window)
    show_loan_risk(load_window("sba_lookup", window), vintage_table, window)

with about_tab:
    show_about(vintage_table)
