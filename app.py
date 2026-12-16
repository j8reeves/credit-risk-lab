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
GRAY = "rgba(128, 128, 128, 0.35)"
MIN_LOANS = 1_000  # smaller groups give unreliable rates
MAX_BARS = 15
SMALL_SAMPLE = 100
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


def get_rates(table):
    """Turn loan counts and dollars into the three rates the lookup shows."""
    total = table[["loans", "defaults", "approved_dollars", "defaulted_dollars", "loss_dollars"]].sum()
    return {
        "loans": int(total["loans"]),
        "default": total["defaults"] / total["loans"] if total["loans"] else None,
        "severity": (
            total["loss_dollars"] / total["defaulted_dollars"]
            if total["defaulted_dollars"] else None
        ),
        "loss": (
            total["loss_dollars"] / total["approved_dollars"]
            if total["approved_dollars"] else None
        ),
    }


def show_rate(column, label, rate, average, help_text):
    if rate is None:
        column.metric(label, "None", help=help_text)
        return
    delta = None if average is None else f"{(rate - average) * 100:+.1f} pts vs. average"
    column.metric(label, f"{rate:.1%}", delta, delta_color="inverse", help=help_text)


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


def show_lookup(lookup, last_year, window):
    st.subheader("How have loans like this one performed?")
    choices = pick_loan(lookup, "lookup")
    with_crisis = st.toggle(
        "Include the 2008 crisis",
        help=f"Off: loans approved in fiscal years 2010 to {last_year}. On: 2001 to {last_year}.",
    )
    start = 2001 if with_crisis else 2010

    everyone = lookup[lookup["start_year"] == start]
    similar = everyone
    for column, choice in choices.items():
        if choice != "All":
            similar = similar[similar[column] == choice]
    rates, average = get_rates(similar), get_rates(everyone)

    if rates["loans"] == 0:
        st.warning("No loans match. Try a broader choice.")
        return

    # Only compare with the average when there is a choice and enough loans.
    narrowed = any(choice != "All" for choice in choices.values())
    compare = narrowed and rates["loans"] >= SMALL_SAMPLE
    shown_average = average if compare else dict.fromkeys(average)

    with st.container(border=True):
        columns = st.columns(3)
        show_rate(
            columns[0], "Default rate", rates["default"], shown_average["default"],
            f"Share of loans charged off within {window} years of approval.",
        )
        show_rate(
            columns[1], "Loss severity", rates["severity"], shown_average["severity"],
            "For loans that defaulted: dollars charged off, divided by dollars approved.",
        )
        show_rate(
            columns[2], "Loss rate", rates["loss"], shown_average["loss"],
            f"For all loans: dollars charged off within {window} years, divided by dollars approved. "
            "Large loans count more. Before recoveries and the SBA guarantee.",
        )
        st.caption(f"Based on {rates['loans']:,} loans approved in fiscal years {start} to {last_year}")

    if rates["loans"] < SMALL_SAMPLE:
        st.warning(
            f"Only {rates['loans']:,} loans match, so these rates are unreliable. "
            "Try a broader choice."
        )
    elif compare:
        gap = round(rates["default"] * 100, 1) - round(average["default"] * 100, 1)
        compared = "about as often as" if abs(gap) < 0.1 else (
            "more often than" if gap > 0 else "less often than"
        )
        st.markdown(
            f"Loans like this defaulted **{compared}** the average SBA 7(a) loan: "
            f"{rates['default']:.1%}, compared with {average['default']:.1%}."
        )


def show_headlines(vintages, window):
    total = vintages.sum(numeric_only=True)
    columns = st.columns(4)
    columns[0].metric("Loans analyzed", f"{total['loans'] / 1e6:.2f}M")
    columns[1].metric(
        f"{window}-year default rate",
        f"{total['defaults'] / total['loans']:.1%}",
        help=f"Share of loans charged off within {window} years of approval.",
    )
    columns[2].metric(
        "Charged off to date",
        f"{total['charged_off_ever'] / total['loans']:.1%}",
        help="Share of the same loans charged off at any time so far.",
    )
    columns[3].metric(
        f"{window}-year gross loss rate",
        f"{total['loss_dollars'] / total['approved_dollars']:.1%}",
        help=f"Dollars charged off within {window} years, before any recoveries, "
        "divided by dollars approved.",
    )


def show_trend(vintages, window):
    vintages = vintages.assign(rate=vintages["defaults"] / vintages["loans"])
    peak = vintages.loc[vintages["rate"].idxmax()]

    st.subheader(f"Loans approved in {peak['fiscal_year']:.0f} defaulted most often")
    st.caption(f"Share of loans charged off within {window} years, by fiscal year of approval")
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

    recent = vintages[vintages["fiscal_year"] >= 2010]
    recent_rate = recent["defaults"].sum() / recent["loans"].sum()
    st.markdown(
        f"**Takeaway:** {peak['rate']:.1%} of loans approved in {peak['fiscal_year']:.0f} "
        f"defaulted within {window} years, compared with {recent_rate:.1%} of loans approved "
        f"from 2010 to {vintages['fiscal_year'].max()}."
    )
    show_download(
        vintages[["fiscal_year", "loans", "defaults", "rate"]]
        .rename(columns={"rate": f"default_rate_{window}yr"}),
        "default_rate_by_year",
    )


def show_curves(curves, window):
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

    # Compare at the chosen window, or at the latest age a newer vintage has reached.
    age = min(window, vintage["years_since_approval"].max())
    same_age = curves[curves["years_since_approval"] == age]
    rate = same_age.loc[same_age["fiscal_year"] == chosen, "rate"].iloc[0]
    average = same_age["defaults"].sum() / same_age["loans"].sum()
    st.markdown(
        f"**Takeaway:** {rate:.1%} of loans approved in {chosen} were charged off within "
        f"{age} {'year' if age == 1 else 'years'}, compared with {average:.1%} across all years shown."
    )
    show_download(
        curves.rename(columns={"rate": "cumulative_default_rate"}), "default_timing_curves"
    )


def show_breakdown(segments, window):
    st.subheader("Where the risk is")
    first, last = int(segments["fiscal_year"].min()), int(segments["fiscal_year"].max())
    left, right = st.columns(2)
    dimension = left.selectbox("Compare by", ["Industry", "State", "Loan size", "Loan type"])
    start, end = right.slider("Fiscal years approved", first, last, (2010, last))

    chosen = segments[
        (segments["dimension"] == dimension) & segments["fiscal_year"].between(start, end)
    ]
    table = chosen.groupby("category", as_index=False)[
        ["loans", "defaults", "approved_dollars", "loss_dollars"]
    ].sum()
    average = table["defaults"].sum() / table["loans"].sum()
    table["rate"] = table["defaults"] / table["loans"]
    table["loss_rate"] = table["loss_dollars"] / table["approved_dollars"]
    table = table[table["loans"] >= MIN_LOANS].sort_values("rate", ascending=False)
    if dimension == "Loan size":
        table = table.set_index("category").reindex(SIZE_ORDER).dropna().reset_index()

    bars = table.head(MAX_BARS)
    note = f"The {MAX_BARS} highest are charted; all are in the table. " if len(table) > MAX_BARS else ""
    st.caption(
        f"{window}-year default rate. The average is {average:.1%}. {note}"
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

    known = table[~table["category"].str.contains("ot reported")]
    if len(known) > 1:
        high, low = known.loc[known["rate"].idxmax()], known.loc[known["rate"].idxmin()]
        takeaway = (
            f"**Takeaway:** the highest default rate was {high['rate']:.1%} "
            f"({high['category']}) and the lowest was {low['rate']:.1%} ({low['category']})."
        )
        st.markdown(takeaway.replace("$", r"\$"))  # a plain $ would start a math formula

    with st.expander("See the numbers"):
        st.dataframe(
            table[["category", "loans", "defaults", "rate", "loss_rate"]],
            hide_index=True,
            column_config={
                "category": dimension,
                "loans": st.column_config.NumberColumn("Loans", format="localized"),
                "defaults": st.column_config.NumberColumn("Defaults", format="localized"),
                "rate": st.column_config.NumberColumn(f"{window}-year default rate", format="percent"),
                "loss_rate": st.column_config.NumberColumn(f"{window}-year gross loss rate", format="percent"),
            },
        )
    show_download(
        table[["category", "loans", "defaults", "rate", "loss_rate"]].rename(
            columns={"category": dimension.lower().replace(" ", "_"),
                     "rate": f"default_rate_{window}yr",
                     "loss_rate": f"gross_loss_rate_{window}yr"}
        ),
        "default_rate_comparison",
    )


def show_about(vintages):
    as_of = pd.to_datetime(vintages["as_of"].iloc[0])
    st.markdown(
        f"""
#### How this is measured
- **Default** means the loan was charged off within 2 or 5 years of approval, whichever you choose.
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
    window = st.radio(
        "Count a loan as a default if it was charged off",
        [2, 5],
        index=1,
        format_func=lambda years: f"Within {years} years",
        horizontal=True,
    )
    st.caption(
        "Charge-offs are recorded months after a loan stops paying, so recent years may look "
        "slightly better than they will end up. The SBA also made payments on many loans in "
        "2020 and 2021 as COVID-era relief, which likely lowered defaults."
    )
    vintage_table = load_window("sba_vintages", window)
    lookup_tab, trends_tab, compare_tab = st.tabs(["Lookup", "Trends", "Compare"])

    with lookup_tab:
        show_lookup(load_window("sba_lookup", window), vintage_table["fiscal_year"].max(), window)

    with trends_tab:
        show_headlines(vintage_table, window)
        show_trend(vintage_table, window)
        show_curves(load_table("sba_curves"), window)

    with compare_tab:
        show_breakdown(load_window("sba_segments", window), window)

with about_tab:
    show_about(vintage_table)
