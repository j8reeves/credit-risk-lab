"""Build the small tables behind the Find a Lender page.

Run from the project folder, after download_sba.py, with:
python scripts/summarize_lenders.py

Uses loans approved in the last 3 fiscal years. Cancelled loans are left out, but
approved loans that have not been paid out yet are kept, because they still show
which lenders are active and what terms they offer.
"""

from itertools import product

import pandas as pd

from summarize_sba import OUT_DIR, add_measures, load_loans

RECENT_YEARS = 3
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


def main():
    loans, as_of = load_loans(leave_out=["CANCLD"])
    loans = add_measures(loans)

    last_year = loans["fiscal_year"].max()
    first_year = last_year - RECENT_YEARS + 1
    loans = loans[loans["fiscal_year"] >= first_year].rename(
        columns={"GrossApproval": "amount", "InitialInterestRate": "rate", "TermInMonths": "term_months"}
    )
    loans["guaranteed"] = loans["SBAGuaranteedApproval"] / loans["amount"]
    for column in LENDER:
        loans[column] = loans[column].fillna("Not reported").str.strip()
    loans["BankCity"] = loans["BankCity"].str.title()  # some cities are in all capitals

    terms = build_terms(loans).assign(
        first_year=first_year, last_year=last_year, as_of=as_of.date()
    )

    # Give each lender a short number so the big table does not repeat long names.
    lenders = loans[LENDER].drop_duplicates().sort_values(LENDER).reset_index(drop=True)
    lenders.insert(0, "lender_id", lenders.index + 1)
    counts = (
        loans.merge(lenders, on=LENDER)
        .groupby(GROUPS + ["lender_id"]).size().rename("loans").reset_index()
    )
    if counts["loans"].sum() != len(loans):
        raise SystemExit("The lender counts do not add up to the total.")

    tables = {"lender_terms": terms, "lender_counts": counts, "lenders": lenders}
    for name, table in tables.items():
        path = OUT_DIR / f"{name}.csv"
        table.to_csv(path, index=False, lineterminator="\n")
        print(f"Saved {path.name}: {len(table):,} rows, {path.stat().st_size / 1024:,.0f} KB")


if __name__ == "__main__":
    main()
