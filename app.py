"""Lenders Lens: the Streamlit app. Run with: streamlit run app.py"""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

SITE_NAME = "Lenders Lens"
DATA_DIR = Path(__file__).parent / "data" / "processed"
SOURCE_URL = "https://data.sba.gov/dataset/7a-504-foia"
FRED_URL = "https://fred.stlouisfed.org/series/DRTSCIS"
CODE_URL = "https://github.com/j8reeves/credit-risk-lab"
EMAIL = "reeves.457@osu.edu"
LINKEDIN_URL = "https://www.linkedin.com/in/justinxreeves/"
BLUE = "#0a84ff"
RECENT_START = 2010  # compare loans approved since the 2008 crisis
MIN_LOANS = 1_000  # leave smaller industries out of the comparison
SMALL_SAMPLE = 50  # widen the risk search below this many loans
MIN_SIMILAR = 30  # widen the lender search below this many loans
TOP_LENDERS = 10
GAUGE_LIMIT = 80  # the bank survey has ranged from about -25 to 75
SIZE_ORDER = [
    "Up to $50K", "$50K to $150K", "$150K to $350K", "$350K to $1M", "Over $1M",
]

# Rounded tiles and grouped lists on a black background.
STYLE = """
<style>
.block-container { max-width: 760px; padding-top: 4rem; padding-bottom: 4rem; }
h1 { font-weight: 700 !important; letter-spacing: -0.03em; font-size: clamp(2rem, 8vw, 2.75rem) !important; }
h3 { font-weight: 600 !important; letter-spacing: -0.02em; font-size: 1.3rem !important; }

/* Home screen */
.st-key-hero { padding: 2rem 0 1.5rem; }
.st-key-hero h1, .st-key-hero p { text-align: center; width: 100%; }
.st-key-hero h1 { font-size: clamp(2.6rem, 9vw, 4rem) !important; }
.st-key-hero p { font-size: 1.15rem; color: #98989d; }
[class*="st-key-card_"] button {
    height: 10.5rem; padding: 1.4rem; text-align: left; justify-content: flex-start;
    background: #1c1c1e; border: none; border-radius: 22px;
    transition: transform 0.2s ease, background 0.2s ease;
}
[class*="st-key-card_"] button > div { justify-content: flex-start; }
[class*="st-key-card_"] button:hover { background: #2c2c2e; transform: scale(1.02); }
[class*="st-key-card_"] button p {
    color: #98989d; line-height: 1.5; white-space: normal; overflow: visible;
}
[class*="st-key-card_"] button strong { color: #f5f5f7; font-size: 1.15rem; font-weight: 600; }
[class*="st-key-card_"] button [data-testid="stIconMaterial"],
[class*="st-key-card_"] button [role="img"] { font-size: 1.8rem; }
.st-key-footer { align-items: center; }

/* Number tiles */
[class*="st-key-tiles"] > div { flex: 1 1 150px; width: auto !important; }
.st-key-tiles_wide > div { flex-basis: 220px; }
[data-testid="stMetric"] { background: #1c1c1e; border-radius: 18px; padding: 1rem 1.1rem; }
[data-testid="stMetricLabel"] { color: #98989d; }
[data-testid="stMetricValue"] { font-size: 1.6rem; font-weight: 600; letter-spacing: -0.02em; }

/* Grouped lists */
[class*="st-key-list_"] { background: #1c1c1e; border-radius: 18px; padding: 0.25rem 1.1rem; }
[class*="st-key-row_"] { border-bottom: 1px solid #2c2c2e; padding: 0.7rem 0; }
[class*="st-key-list_"] > div:last-child [class*="st-key-row_"],
[class*="st-key-list_"] > [class*="st-key-row_"]:last-child { border-bottom: none; }
</style>
"""


# ---------- Loading data ----------

@st.cache_data
def read_table(path, last_changed):
    """Read a table once. A new last_changed time makes the app read it again."""
    return pd.read_csv(path)


def load_table(name):
    path = DATA_DIR / f"{name}.csv"
    return read_table(path, path.stat().st_mtime_ns)


def load_window(name, window):
    """Load a table and keep only the rows for the chosen window."""
    table = load_table(name)
    return table[table["window_years"] == window]


def lender_labels(lenders):
    """City and state tell apart lenders that share a name."""
    return lenders["BankName"] + " (" + lenders["BankCity"] + ", " + lenders["BankState"] + ")"


# ---------- Shared pieces ----------

def show_chart(figure, height, key):
    figure.update_layout(
        height=height, margin=dict(l=0, r=0, t=24, b=0), showlegend=False,
        paper_bgcolor="rgba(0, 0, 0, 0)", plot_bgcolor="rgba(0, 0, 0, 0)",
    )
    figure.update_xaxes(fixedrange=True, showgrid=False)
    figure.update_yaxes(fixedrange=True)
    st.plotly_chart(figure, width="stretch", key=key, config={"displayModeBar": False})


def start_page(title):
    st.page_link(HOME, label="Home", icon=":material/arrow_back:")
    st.title(title)


def pick_loan(table):
    """Show the state, industry and loan size inputs, and return the choices.

    Choices are remembered, so they carry over from one page to the next.
    """
    saved = st.session_state.setdefault("loan", {})
    choices = {}
    for column, place in zip(["State", "Industry", "Loan size"], st.columns(3)):
        if column == "Loan size":
            names = SIZE_ORDER
        else:
            names = sorted(
                name for name in table[column].unique()
                if name != "All" and "ot reported" not in name
            )
        options = ["All"] + names
        if column not in st.session_state and saved.get(column) in options:
            st.session_state[column] = saved[column]
        choices[column] = place.selectbox(column, options, key=column)
    st.session_state["loan"] = dict(choices)
    return choices


def widen(choices, count_loans, minimum):
    """With too few similar loans, ignore industry first, then loan size."""
    widened = []
    for column, label in [("Industry", "all industries"), ("Loan size", "all loan sizes")]:
        if count_loans(choices) < minimum and choices[column] != "All":
            choices[column] = "All"
            widened.append(label)
    if widened:
        st.info(f"Limited data for this selection. Results include {' and '.join(widened)}.")
    total = count_loans(choices)
    if total < minimum:
        st.warning(f"Based on only {total} loans. Results may not be representative.")


def keep_similar(table, choices):
    for column, choice in choices.items():
        if choice != "All":
            table = table[table[column] == choice]
    return table


def list_row(name):
    """One line of a list, with a name on the left and a number on the right."""
    return st.container(
        key=f"row_{name}", horizontal=True, horizontal_alignment="distribute",
        vertical_alignment="center",
    )


def show_list(values, number_format, key):
    with st.container(key=f"list_{key}", gap=None):
        for name, value in values.items():
            with list_row(f"{key}_{name}"):
                st.markdown(name, width="content")
                st.caption(number_format.format(value), width="content")


# ---------- Pages ----------

def home_page():
    with st.container(key="hero"):
        st.title(SITE_NAME, anchor=False)
        st.markdown("SBA loan data, made simple.")

    cards = [
        (LENDERS, "search", "Compare lenders and typical terms"),
        (PROFILE, "account_balance", "Look up a specific lender's SBA activity"),
        (CONDITIONS, "speed", "See whether banks are tightening or easing"),
        (RISK, "shield", "See how often similar loans are charged off"),
    ]
    for row in (cards[:2], cards[2:]):
        for place, (page, icon, text) in zip(st.columns(2), row):
            label = f":blue[:material/{icon}:]  \n**{page.title}**  \n{text}"
            if place.button(label, key=f"card_{page.url_path}", width="stretch"):
                st.switch_page(page)

    st.space("small")
    with st.container(key="footer"):
        st.page_link(ABOUT, label="About")


def lenders_page():
    start_page("Find a Lender")
    terms, counts, lenders = (
        load_table(name) for name in ["lender_terms", "lender_counts", "lenders"]
    )
    choices = pick_loan(terms)

    def find_terms(choices):
        return terms[(terms[list(choices)] == pd.Series(choices)).all(axis=1)]

    widen(choices, lambda picked: find_terms(picked)["loans"].sum(), MIN_SIMILAR)
    similar = find_terms(choices).iloc[0]

    st.space("small")
    with st.container(horizontal=True, key="tiles"):
        st.metric("Typical loan", f"${similar['amount']:,.0f}", width=155)
        st.metric(
            "Interest rate", f"{similar['rate']:.2f}%", width=155,
            help="The rate at approval. Many SBA loans have variable rates.",
        )
        st.metric("Loan term", f"{similar['term_months'] / 12:.3g} years", width=155)
        st.metric(
            "SBA guarantee", f"{similar['guaranteed']:.0%}", width=155,
            help="The share of the loan the SBA guarantees to the lender. "
            "The borrower is still responsible for the full balance.",
        )
    st.caption(
        f"Median of {similar['loans']:,} similar loans approved in fiscal years "
        f"{similar['first_year']} to {similar['last_year']}"
    )

    st.subheader("Most active lenders")
    st.caption("Select a lender to see its profile.")
    top = (
        keep_similar(counts, choices).groupby("lender_id", as_index=False)["loans"].sum()
        .merge(lenders, on="lender_id")
        .sort_values(["loans", "BankName"], ascending=[False, True])
        .head(TOP_LENDERS)
    )
    with st.container(key="list_lenders", gap=None):
        for label, (_, lender) in zip(lender_labels(top), top.iterrows()):
            with list_row(f"lender_{lender['lender_id']}"):
                if st.button(lender["BankName"], key=f"open_{lender['lender_id']}", type="tertiary"):
                    st.session_state["open_lender"] = label
                    st.switch_page(PROFILE)
                st.caption(f"{lender['loans']:,} loans", width="content")

    with st.expander("Notes"):
        st.markdown(
            "Lenders are ranked by number of similar loans. This is not a recommendation. Loans "
            "are listed under their current holder, which may differ from the original lender. "
            "The data covers approved loans only, so it cannot show approval odds."
        )


def profile_page():
    start_page("Lender Profile")
    lenders, counts, years = (
        load_table(name) for name in ["lenders", "lender_counts", "lender_years"]
    )
    labels = lender_labels(lenders)
    if "open_lender" in st.session_state:  # arrived by selecting a lender on another page
        st.session_state["lender"] = st.session_state.pop("open_lender")
    chosen = st.selectbox(
        "Lender", labels, index=None, key="lender",
        placeholder="Type a lender's name", label_visibility="collapsed",
    )
    if chosen is None:
        st.caption("Includes lenders with SBA 7(a) loans approved in the last 3 fiscal years.")
        return
    lender = lenders[labels == chosen].iloc[0]

    vintages = load_window("sba_vintages", 5)
    vintages = vintages[vintages["fiscal_year"] >= RECENT_START]
    first, last = vintages["fiscal_year"].min(), vintages["fiscal_year"].max()
    average = vintages["defaults"].sum() / vintages["loans"].sum()
    enough = lender["funded_loans"] >= SMALL_SAMPLE

    st.space("small")
    with st.container(horizontal=True, key="tiles"):
        st.metric("Loans, last 3 years", f"{lender['recent_loans']:,}", width=180)
        st.metric("Typical loan", f"${lender['typical_amount']:,.0f}", width=180)
        st.metric(
            "Charge-off rate",
            f"{lender['charged_off'] / lender['funded_loans']:.1%}" if enough else "Limited data",
            width=180,
            help="Share of loans written off as a loss within 5 years of approval.",
        )
    if enough:
        st.caption(
            f"Charge-off rate covers {lender['funded_loans']:,} loans approved from {first} to "
            f"{last}. The SBA average is {average:.1%}."
        )
    else:
        st.caption(f"A charge-off rate requires at least {SMALL_SAMPLE} loans from {first} to {last}.")

    st.subheader("Loans approved per year")
    own_years = years[years["lender_id"] == lender["lender_id"]]
    figure = go.Figure(
        go.Bar(
            x=own_years["fiscal_year"], y=own_years["loans"],
            marker=dict(color=BLUE, cornerradius=4),
            hovertemplate="%{x}: %{y:,} loans<extra></extra>",
        )
    )
    figure.update_xaxes(
        tickformat="d", dtick=4,
        range=[years["fiscal_year"].min() - 0.6, years["fiscal_year"].max() + 0.6],
    )
    figure.update_yaxes(tickformat=",d", rangemode="tozero", nticks=4)
    show_chart(figure, 240, "lender_years")

    st.subheader("Top industries")
    own_loans = counts[counts["lender_id"] == lender["lender_id"]]
    shares = own_loans.groupby("Industry")["loans"].sum() / own_loans["loans"].sum()
    show_list(shares.drop("Not reported", errors="ignore").nlargest(5), "{:.0%}", "industries")

    with st.expander("Notes"):
        st.markdown(
            "Top industries cover the last 3 fiscal years. Lenders serve different types of "
            "businesses, so a higher charge-off rate does not necessarily mean weaker lending."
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


def conditions_page():
    start_page("Lending Conditions")
    conditions = load_table("lending_conditions").set_index("name")
    survey, prime = conditions.loc["bank_standards"], conditions.loc["prime_rate"]
    survey_date, prime_date = pd.to_datetime(survey["date"]), pd.to_datetime(prime["date"])
    label, sentence = describe_standards(survey["value"])

    st.markdown(sentence)
    st.space("small")
    with st.container(horizontal=True, key="tiles_wide"):
        st.metric("Bank lending standards", label, width=280)
        st.metric(
            "Prime rate", f"{prime['value']:.2f}%", width=155,
            help="The base rate banks use to price many loans, including many SBA loans.",
        )
    show_gauge(survey["value"])
    st.caption(
        f"Bank survey: {survey_date:%B %Y}. Prime rate: {prime_date:%B} {prime_date.day}, "
        f"{prime_date.year}."
    )
    with st.expander("Notes"):
        st.markdown(
            "The survey covers bank loans to small firms in general, not only SBA loans. Tighter "
            "standards can mean stricter requirements or a harder approval process."
        )


def show_gauge(reading):
    figure = go.Figure(
        go.Scatter(
            x=[-GAUGE_LIMIT, GAUGE_LIMIT], y=[0, 0], mode="lines",
            line=dict(color="#2c2c2e", width=8), hoverinfo="skip",
        )
    )
    figure.add_scatter(
        x=[max(-GAUGE_LIMIT, min(GAUGE_LIMIT, reading))], y=[0], mode="markers",
        marker=dict(color="#f5f5f7", size=24),
        hovertemplate=f"Share tightening minus share easing: {reading:.1f}%<extra></extra>",
    )
    figure.update_xaxes(
        range=[-GAUGE_LIMIT * 1.1, GAUGE_LIMIT * 1.1], zeroline=False,
        tickvals=[-GAUGE_LIMIT * 0.9, 0, GAUGE_LIMIT * 0.9], ticktext=["Easier", "Steady", "Tighter"],
    )
    figure.update_yaxes(visible=False, range=[-1, 1])
    show_chart(figure, 110, "gauge")


def risk_page():
    start_page("Loan Risk")
    window = st.segmented_control(
        "Charged off", [2, 5], default=5, label_visibility="collapsed",
        format_func=lambda years: f"Within {years} years",
    ) or 5  # clicking the selected option clears it, so fall back to 5
    lookup, vintages = load_window("sba_lookup", window), load_window("sba_vintages", window)
    choices = pick_loan(lookup)

    widen(choices, lambda picked: keep_similar(lookup, picked)["loans"].sum(), SMALL_SAMPLE)
    similar = keep_similar(lookup, choices)
    total = similar["loans"].sum()

    st.space("small")
    with st.container(horizontal=True, key="tiles"):
        st.metric(
            "Charge-off rate", f"{similar['defaults'].sum() / total:.1%}", width=180,
            help=f"Share of similar loans written off as a loss within {window} years of approval.",
        )
        st.metric(
            "SBA average", f"{lookup['defaults'].sum() / lookup['loans'].sum():.1%}", width=180
        )
    st.caption(
        f"Based on {total:,} similar loans approved from {RECENT_START} to "
        f"{vintages['fiscal_year'].max()}"
    )

    show_history(vintages, window)
    show_industries(lookup)

    with st.expander("Notes"):
        st.markdown(
            "A charge-off means the loan was written off as a loss. Rates for recent years may "
            "rise as more charge-offs are recorded, and COVID-era relief payments likely lowered "
            "them. The chart and industry list cover all SBA 7(a) loans."
        )


def show_history(vintages, window):
    vintages = vintages.assign(rate=vintages["defaults"] / vintages["loans"])
    peak = vintages.loc[vintages["rate"].idxmax()]

    st.subheader(f"Charge-offs peaked for loans approved in {peak['fiscal_year']:.0f}")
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
    figure.update_yaxes(tickformat=".0%", range=[0, peak["rate"] * 1.15], nticks=4)
    show_chart(figure, 260, "history")
    st.caption(f"Share of all SBA 7(a) loans charged off within {window} years, by year approved")


def show_industries(lookup):
    table = lookup.groupby("Industry")[["loans", "defaults"]].sum()
    table = table[(table["loans"] >= MIN_LOANS) & (table.index != "Not reported")]
    rates = (table["defaults"] / table["loans"]).sort_values(ascending=False)

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Highest by industry")
        show_list(rates.head(3), "{:.1%}", "highest")
    with right:
        st.subheader("Lowest by industry")
        show_list(rates.tail(3)[::-1], "{:.1%}", "lowest")


def about_page():
    start_page("About")
    as_of = pd.to_datetime(load_table("sba_vintages")["as_of"].iloc[0])
    conditions = load_table("lending_conditions").set_index("name")
    survey_date = pd.to_datetime(conditions.loc["bank_standards", "date"])
    st.markdown(
        f"""
Hi, my name is Justin Reeves, and I built this website to gain more insight into historical
trends in the SBA small business loan space. I am always open to connecting with other
people interested in credit, so feel free to reach out below.

[{EMAIL}](mailto:{EMAIL}) · [LinkedIn]({LINKEDIN_URL}) · [View the code]({CODE_URL})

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
"""
    )


# ---------- Start the app ----------

HOME = st.Page(home_page, title=SITE_NAME, default=True)
LENDERS = st.Page(lenders_page, title="Find a Lender", url_path="find-a-lender")
PROFILE = st.Page(profile_page, title="Lender Profile", url_path="lender-profile")
CONDITIONS = st.Page(conditions_page, title="Lending Conditions", url_path="lending-conditions")
RISK = st.Page(risk_page, title="Loan Risk", url_path="loan-risk")
ABOUT = st.Page(about_page, title="About", url_path="about")

st.set_page_config(layout="centered")
st.html(STYLE)
st.navigation([HOME, LENDERS, PROFILE, CONDITIONS, RISK, ABOUT], position="hidden").run()
