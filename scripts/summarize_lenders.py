"""Build the small tables behind the Find a Lender and Lender Profile pages.

Run from the project folder, after download_sba.py, with:
python scripts/summarize_lenders.py

Uses loans approved in the last 3 fiscal years, plus older loans for each lender's
history and charge-off rate. Cancelled loans are left out, but approved loans that
have not been paid out yet are kept, because they still show which lenders are
active and what terms they offer.
"""

from itertools import product

import pandas as pd

from summarize_sba import NEVER_FUNDED, OUT_DIR, add_measures, apply_window, load_loans

RECENT_YEARS = 3
HISTORY_START = 2010
CHARGE_OFF_YEARS = 5
GROUPS = ["State", "Industry", "Loan size"]
LENDER = ["BankName", "BankCity", "BankState"]  # city and state separate banks that share a name


def build_terms(loans):
    """Typical (median) terms for every mix of state, industry and size, including "All"."""
    tables = []
    for use in product([True, False], repeat=len(GROUPS)):
        # Set a column to "All" to ignore it, then group as usual.
        ignored = {name: "All" for name, used in zip(GROUPS, use) if not used}
        tables.append(
            loans.assign(**ignored).groupby(GROUPS).agg(
                loans=("amount", "size"),
                amount=("amount", "median"),
                rate=("rate", "median"),
                term_months=("term_months", "median"),
                guaranteed=("guaranteed", "median"),
            ).round(4).reset_index()
        )
    return pd.concat(tables)


def add_history(lenders, history, as_of):
    """Add each lender's charge-off counts, and count its loans per year."""
    history = history.merge(lenders[["lender_id"] + LENDER], on=LENDER)
    years = history.groupby(["lender_id", "fiscal_year"]).size().rename("loans").reset_index()

    funded = history[~history["LoanStatus"].isin(NEVER_FUNDED)]
    charge_offs = apply_window(funded, CHARGE_OFF_YEARS, as_of).groupby("lender_id").agg(
        funded_loans=("default", "size"), charged_off=("default", "sum")
    )
    lenders = lenders.merge(charge_offs, on="lender_id", how="left")
    columns = ["funded_loans", "charged_off"]
    lenders[columns] = lenders[columns].fillna(0).astype(int)
    return lenders, years


def main():
    loans, as_of = load_loans(leave_out=["CANCLD"])
    loans = add_measures(loans)

    for column in LENDER:
        loans[column] = loans[column].fillna("Not reported").str.strip()
    loans["BankCity"] = loans["BankCity"].str.title()  # some cities are in all capitals
    history = loans[loans["fiscal_year"] >= HISTORY_START]

    last_year = loans["fiscal_year"].max()
    first_year = last_year - RECENT_YEARS + 1
    loans = loans[loans["fiscal_year"] >= first_year].rename(
        columns={"GrossApproval": "amount", "InitialInterestRate": "rate", "TermInMonths": "term_months"}
    )
    loans["guaranteed"] = loans["SBAGuaranteedApproval"] / loans["amount"]

    terms = build_terms(loans).assign(
        first_year=first_year, last_year=last_year, as_of=as_of.date()
    )

    # Give each lender a short number so the big table does not repeat long names.
    lenders = loans.groupby(LENDER, as_index=False).agg(
        recent_loans=("amount", "size"), typical_amount=("amount", "median")
    )
    lenders.insert(0, "lender_id", lenders.index + 1)
    counts = (
        loans.merge(lenders, on=LENDER)
        .groupby(GROUPS + ["lender_id"]).size().rename("loans").reset_index()
    )
    if counts["loans"].sum() != len(loans):
        raise SystemExit("The lender counts do not add up to the total.")

    lenders, years = add_history(lenders, history, as_of)
    tables = {
        "lender_terms": terms, "lender_counts": counts,
        "lender_years": years, "lenders": lenders,
    }
    for name, table in tables.items():
        path = OUT_DIR / f"{name}.csv"
        table.to_csv(path, index=False, lineterminator="\n")
        print(f"Saved {path.name}: {len(table):,} rows, {path.stat().st_size / 1024:,.0f} KB")


if __name__ == "__main__":
    main()
