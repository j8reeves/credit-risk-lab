"""Credit Risk Lab: the Streamlit app. Run with: streamlit run app.py"""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DATA_DIR = Path(__file__).parent / "data" / "processed"
SOURCE_URL = "https://data.sba.gov/dataset/7a-504-foia"
FRED_URL = "https://fred.stlouisfed.org/series/DRTSCIS"
CODE_URL = "https://github.com/j8reeves/credit-risk-lab"
EMAIL = "reeves.457@osu.edu"
LINKEDIN_URL = "https://www.linkedin.com/in/justinxreeves/"
BLUE = "#338ced"
RECENT_START = 2010  # compare loans approved since the 2008 crisis
MIN_LOANS = 1_000  # leave smaller industries out of the comparison
SMALL_SAMPLE = 50  # widen the risk search below this many loans
MIN_SIMILAR = 30  # widen the lender search below this many loans
TOP_LENDERS = 10
GAUGE_LIMIT = 80  # the bank survey has ranged from about -25 to 75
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


def describe_standards(reading):
    """Turn the bank survey reading into a short label and a sentence."""
    if abs(reading) < 2:
        return "Steady", "About as many banks are tightening standards for small businesses as easing them."
    if abs(reading) < 10:
        size, start = "Slightly ", "Slightly more"
    elif abs(reading) < 30:
        size, start = "", "More"
    else:
        size, start = "Much ", "Far more"
    if reading > 0:
        label = f"{size}tighter".capitalize()
        return label, f"{start} banks are tightening standards for small businesses than easing them."
    label = f"{size}easier".capitalize()
    return label, f"{start} banks are easing standards for small businesses than tightening them."


def show_conditions(conditions):
    conditions = conditions.set_index("name")
    survey, prime = conditions.loc["bank_standards"], conditions.loc["prime_rate"]
    survey_date, prime_date = pd.to_datetime(survey["date"]), pd.to_datetime(prime["date"])
    label, sentence = describe_standards(survey["value"])

    st.subheader("Are banks tightening or easing?")
    st.markdown(sentence)
    with st.container(border=True):
        with st.container(horizontal=True):
            st.metric("Bank lending standards", label, width=280)
            st.metric(
                "Prime rate", f"{prime['value']:.2f}%", width=150,
                help="The base rate banks use to price many loans, including many SBA loans.",
            )
        show_gauge(survey["value"])
        st.caption(
            f"Bank survey: {survey_date:%B %Y}. Prime rate: {prime_date:%B} {prime_date.day}, "
            f"{prime_date.year}."
        )
    st.caption(
        "The survey covers bank loans to small firms in general, not only SBA loans. Tighter "
        "standards can mean stricter requirements or a harder approval process."
    )


def show_gauge(reading):
    figure = go.Figure(
        go.Scatter(
            x=[-GAUGE_LIMIT, GAUGE_LIMIT], y=[0, 0], mode="lines",
            line=dict(color="rgba(128, 128, 128, 0.35)", width=6), hoverinfo="skip",
        )
    )
    figure.add_scatter(
        x=[max(-GAUGE_LIMIT, min(GAUGE_LIMIT, reading))], y=[0], mode="markers",
        marker=dict(color=BLUE, size=20),
        hovertemplate=f"Share tightening minus share easing: {reading:.1f}%<extra></extra>",
    )
    figure.update_xaxes(
        range=[-GAUGE_LIMIT * 1.1, GAUGE_LIMIT * 1.1], showgrid=False, zeroline=False,
        tickvals=[-GAUGE_LIMIT * 0.9, 0, GAUGE_LIMIT * 0.9], ticktext=["Easier", "Steady", "Tighter"],
        fixedrange=True,
    )
    figure.update_yaxes(visible=False, range=[-1, 1], fixedrange=True)
    show_chart(figure, 110, "gauge")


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


def show_about(vintages, conditions):
    as_of = pd.to_datetime(vintages["as_of"].iloc[0])
    survey_date = pd.to_datetime(conditions.set_index("name").loc["bank_standards", "date"])
    st.markdown(
        f"""
#### About the data
- **Approved loans only.** The data does not include declined applications, so it cannot show
  approval odds.
- **Charged off** means the loan was written off as a loss within 2 or 5 years of approval.
  Only loans old enough to have the full 2 or 5 years of history are counted.
- **Not included:** cancelled loans and exact duplicate rows. Charge-off rates also leave out
  loans not yet paid out.

#### Sources
- [SBA 7(a) and 504 FOIA data]({SOURCE_URL}), as of {as_of:%B} {as_of.day}, {as_of.year}
- [Federal Reserve data from FRED]({FRED_URL}), bank survey as of {survey_date:%B %Y}

This site is not affiliated with the SBA or the Federal Reserve.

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


lender_tab, profile_tab, conditions_tab, risk_tab, about_tab = st.tabs(
    ["Find a Lender", "Lender Profile", "Lending Conditions", "Loan Risk", "About"]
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

with conditions_tab:
    show_conditions(load_table("lending_conditions"))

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
    show_about(vintage_table, load_table("lending_conditions"))
