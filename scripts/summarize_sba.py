"""Turn the raw SBA 7(a) loan files into small summary tables in data/processed/.

Run from the project folder, after download_sba.py, with:
python scripts/summarize_sba.py

Method: vintage analysis. Loans are grouped by the fiscal year they were
approved (their "vintage"). A loan counts as a default if it was charged off
within a set window after approval: 2 years or 5 years. Only vintages old enough
to have the full window are compared, so every loan has had the same amount of
time to fail.
"""

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RAW_DIR = DATA_DIR / "raw"
OUT_DIR = DATA_DIR / "processed"

WINDOWS = [2, 5]  # years after approval
LOOKUP_START = 2010  # the Loan Risk page compares loans approved since the 2008 crisis

# Cancelled loans and loans not yet paid out never put money at risk.
NEVER_FUNDED = ["CANCLD", "COMMIT"]

COLUMNS = [
    "AsOfDate", "GrossApproval", "ApprovalDate", "ApprovalFY", "NaicsCode",
    "ProjectState", "LoanStatus", "ChargeOffDate", "BankName", "BankCity",
    "BankState", "InitialInterestRate", "TermInMonths", "SBAGuaranteedApproval",
]

SIZE_LIMITS = [0, 50_000, 150_000, 350_000, 1_000_000, float("inf")]
SIZE_LABELS = [
    "Up to $50K", "$50K to $150K", "$150K to $350K", "$350K to $1M", "Over $1M",
]

# The first two digits of a NAICS code give the industry sector.
SECTORS = {
    "11": "Agriculture",
    "21": "Mining, oil and gas",
    "22": "Utilities",
    "23": "Construction",
    "31": "Manufacturing", "32": "Manufacturing", "33": "Manufacturing",
    "42": "Wholesale trade",
    "44": "Retail trade", "45": "Retail trade",
    "48": "Transportation and warehousing", "49": "Transportation and warehousing",
    "51": "Information",
    "52": "Finance and insurance",
    "53": "Real estate and rental",
    "54": "Professional services",
    "55": "Company management",
    "56": "Administrative and waste services",
    "61": "Education",
    "62": "Health care",
    "71": "Arts and recreation",
    "72": "Hotels and restaurants",
    "81": "Other services",
    "92": "Public administration",
}

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii",
    "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico", "GU": "Guam",
    "VI": "U.S. Virgin Islands",
}


def load_loans(leave_out=NEVER_FUNDED):
    """Read every raw file and return the loans we want, plus the as-of date."""
    files = sorted(RAW_DIR.glob("FOIA_7a_*.csv"))
    if not files:
        raise SystemExit("No loan files found. Run scripts/download_sba.py first.")

    # Two quarters' files in the folder would count every loan twice.
    snapshots = {file.stem.rsplit("_", 1)[-1] for file in files}
    if len(snapshots) != 1:
        raise SystemExit(f"Found files from several quarters {sorted(snapshots)}. Keep only one.")

    # Compare complete rows, so only exact repeats are removed.
    loans = pd.concat((pd.read_csv(file, dtype=str) for file in files), ignore_index=True)
    total = len(loans)
    loans = loans.drop_duplicates()[COLUMNS]
    unique = len(loans)
    as_of = pd.to_datetime(loans["AsOfDate"]).max()

    loans = loans[~loans["LoanStatus"].isin(leave_out)].copy()
    for column in ["ApprovalDate", "ChargeOffDate"]:
        loans[column] = pd.to_datetime(loans[column])
    for column in ["GrossApproval", "ApprovalFY", "InitialInterestRate", "TermInMonths",
                   "SBAGuaranteedApproval"]:
        loans[column] = pd.to_numeric(loans[column])

    print(f"{total:,} rows, {total - unique:,} exact repeats removed, {len(loans):,} loans kept")
    return loans, as_of


def has_full_history(fiscal_year, years, as_of):
    """True if every loan in a vintage is at least this many years old."""
    last_approval = pd.Timestamp(fiscal_year, 9, 30)  # fiscal years end September 30
    return last_approval + pd.DateOffset(years=years) <= as_of


def add_measures(loans):
    """Add the charge-off flag and the groups the app compares."""
    loans["fiscal_year"] = loans["ApprovalFY"]
    loans["charged_off"] = loans["LoanStatus"] == "CHGOFF"

    loans["Industry"] = loans["NaicsCode"].str[:2].map(SECTORS).fillna("Not reported")
    loans["State"] = loans["ProjectState"].map(STATES).fillna("Other or not reported")
    loans["Loan size"] = pd.cut(
        loans["GrossApproval"], SIZE_LIMITS, labels=SIZE_LABELS
    ).astype(object).fillna("Not reported")
    return loans


def apply_window(loans, years, as_of):
    """Keep vintages with enough history, and flag defaults within the window."""
    old_enough = [
        year for year in loans["fiscal_year"].unique() if has_full_history(year, years, as_of)
    ]
    loans = loans[loans["fiscal_year"].isin(old_enough)].copy()
    deadline = loans["ApprovalDate"] + pd.DateOffset(years=years)
    loans["default"] = loans["charged_off"] & (loans["ChargeOffDate"] <= deadline)
    return loans


def count_defaults(groups):
    return groups.agg(loans=("default", "size"), defaults=("default", "sum")).reset_index()


def main():
    loans, as_of = load_loans()
    loans = add_measures(loans)

    vintages, lookups = [], []
    for years in WINDOWS:
        counted = apply_window(loans, years, as_of)
        vintages.append(
            count_defaults(counted.groupby("fiscal_year"))
            .assign(as_of=as_of.date(), window_years=years)
        )
        # One row per mix of industry, state and loan size, for the Loan Risk page.
        recent = counted[counted["fiscal_year"] >= LOOKUP_START]
        lookup = count_defaults(recent.groupby(["Industry", "State", "Loan size"]))
        if lookup["loans"].sum() != len(recent):
            raise SystemExit("The lookup does not add up to the total.")
        lookups.append(lookup.assign(window_years=years))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, parts in {"sba_vintages": vintages, "sba_lookup": lookups}.items():
        table = pd.concat(parts)
        path = OUT_DIR / f"{name}.csv"
        table.to_csv(path, index=False, lineterminator="\n")
        print(f"Saved {path.name}: {len(table):,} rows, {path.stat().st_size / 1024:,.0f} KB")


if __name__ == "__main__":
    main()
