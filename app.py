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
    st.subheader("Who makes loans like yours?")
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
        st.info(f"Few loans matched, so these results include {' and '.join(widened)}.")
    if similar["loans"] < MIN_SIMILAR:
        st.warning(f"Only {similar['loans']} loans matched, so treat these as rough examples.")

    years = f"{similar['first_year']} to {similar['last_year']}"
    with st.container(border=True):
        with st.container(horizontal=True):
            st.metric("Typical amount", f"${similar['amount']:,.0f}", width=150)
            st.metric(
                "Interest rate", f"{similar['rate']:.2f}%", width=150,
                help="The rate when the loan was approved. Many SBA rates change over time.",
            )
            st.metric("Time to repay", f"{similar['term_months'] / 12:.3g} years", width=150)
            st.metric(
                "SBA guarantee", f"{similar['guaranteed']:.0%}", width=150,
                help="The share the SBA promises to repay the lender if the loan goes bad. "
                "You still owe the full loan.",
            )
        st.caption(
            f"The middle value of {similar['loans']:,} similar loans approved in fiscal years {years}"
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

    st.markdown("#### Lenders with the most similar loans")
    st.dataframe(
        top[["BankName", "loans", "Based in"]],
        hide_index=True, width="stretch",
        column_config={
            "BankName": st.column_config.TextColumn("Lender", width="medium"),
            "loans": st.column_config.NumberColumn("Loans", format="localized", width="small"),
        },
    )
    st.caption(
        "This is a starting point, not a recommendation. The SBA lists the lender that holds "
        "each loan now, which may not be the one that made it. The data only covers approved "
        "loans, so it can't show your odds of approval."
    )


def out_of(rate, base):
    """Turn 0.048 into "5 out of 100"."""
    if rate == 0:
        return "None"
    count = round(rate * base)
    return f"{count if count else 'Under 1'} out of {base:,}"


def show_loan_risk(lookup, vintages, window):
    # Few loans go bad within 2 years, so count those out of 1,000 instead of 100.
    base = 100 if window == 5 else 1_000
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
        st.info(f"Few loans matched, so these results include {' and '.join(widened)}.")
    total = similar["loans"].sum()
    if total < SMALL_SAMPLE:
        st.warning(f"Only {total} loans matched, so treat this as a rough guide.")

    yours = similar["defaults"].sum() / total
    average = everyone["defaults"].sum() / everyone["loans"].sum()
    with st.container(border=True):
        with st.container(horizontal=True):
            st.metric("Loans like yours that went bad", out_of(yours, base), width=280)
            st.metric("Average SBA loan", out_of(average, base), width=280)
        st.caption(f"Based on {total:,} similar loans approved from {RECENT_START} to {last_year}")
    st.caption(
        '"Went bad" means the lender gave up on collecting the loan. Recent years may look '
        "better than they will end up, partly because of COVID relief payments."
    )

    show_history(vintages, window, base)
    show_industries(everyone, base)


def show_history(vintages, window, base):
    vintages = vintages.assign(rate=vintages["defaults"] / vintages["loans"])
    peak = vintages.loc[vintages["rate"].idxmax()]

    st.markdown(f"#### Loans from {peak['fiscal_year']:.0f} went bad most often")
    st.caption(f"Loans that went bad within {window} years, out of every {base:,}, by year approved")
    figure = go.Figure(
        go.Scatter(
            x=vintages["fiscal_year"], y=vintages["rate"] * base,
            mode="lines", line=dict(color=BLUE, width=2),
            hovertemplate=f"%{{y:.0f}} out of {base:,}<extra></extra>",
        )
    )
    figure.add_annotation(
        x=peak["fiscal_year"], y=peak["rate"] * base, text=f"{peak['rate'] * base:.0f}",
        showarrow=False, yshift=12,
    )
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(showgrid=False)
    figure.update_yaxes(range=[0, peak["rate"] * base * 1.15])
    show_chart(figure, 300, "history")
    show_download(
        vintages[["fiscal_year", "loans", "defaults", "rate"]].rename(
            columns={"defaults": "went_bad", "rate": "share_went_bad"}
        ),
        "loans_gone_bad_by_year",
    )


def show_industries(everyone, base):
    table = everyone.groupby("Industry")[["loans", "defaults"]].sum()
    table = table[(table["loans"] >= MIN_LOANS) & (table.index != "Not reported")]
    rates = (table["defaults"] / table["loans"]).sort_values(ascending=False)

    st.markdown("#### Industries compared")
    left, right = st.columns(2)
    for column, title, group in [
        (left, "Went bad most often", rates.head(3)),
        (right, "Went bad least often", rates.tail(3)[::-1]),
    ]:
        lines = [f"- {name}: {out_of(rate, base)}" for name, rate in group.items()]
        column.markdown(f"**{title}**\n" + "\n".join(lines))


def show_about(vintages):
    as_of = pd.to_datetime(vintages["as_of"].iloc[0])
    st.markdown(
        f"""
#### How this is measured
- **Went bad** means the lender gave up on collecting the loan (a charge-off) within 2 or
  5 years of approval, whichever you choose.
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
st.caption("A plain-English guide to SBA 7(a) small business loans")


def load_window(name, window):
    """Load a table and keep only the rows for the chosen window."""
    table = load_table(name)
    return table[table["window_years"] == window]


lender_tab, risk_tab, about_tab = st.tabs(["Find a Lender", "Loan Risk", "About"])

with lender_tab:
    show_find_a_lender(
        load_table("lender_terms"), load_table("lender_counts"), load_table("lenders")
    )

with risk_tab:
    st.subheader("How often do loans like yours go bad?")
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
