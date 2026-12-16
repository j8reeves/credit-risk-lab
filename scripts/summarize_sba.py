"""Turn the raw SBA 7(a) loan files into small summary tables in data/processed/.

Run from the project folder, after download_sba.py, with:
python scripts/summarize_sba.py

Method: vintage analysis. Loans are grouped by the fiscal year they were
approved (their "vintage"). A loan counts as a default if it was charged off
within 5 years of approval. Only vintages with a full 5 years of history are
compared, so every loan has had the same amount of time to fail.
"""

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RAW_DIR = DATA_DIR / "raw"
OUT_DIR = DATA_DIR / "processed"

WINDOW_YEARS = 5
MAX_CURVE_YEARS = 10

# The lookup covers two periods: recent years, and a longer one that includes the
# 2008 crisis. It starts in 2001 because many earlier loans have no industry code.
LOOKUP_START_YEARS = [2010, 2001]

# Cancelled loans and loans not yet paid out never put money at risk.
NEVER_FUNDED = ["CANCLD", "COMMIT"]

COLUMNS = [
    "AsOfDate", "GrossApproval", "ApprovalDate", "ApprovalFY", "NaicsCode",
    "ProjectState", "LoanStatus", "ChargeOffDate", "GrossChargeOffAmount",
    "RevolverStatus",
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


def load_loans():
    """Read every raw file and return the funded loans, plus the as-of date."""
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

    loans = loans[~loans["LoanStatus"].isin(NEVER_FUNDED)].copy()
    for column in ["ApprovalDate", "ChargeOffDate"]:
        loans[column] = pd.to_datetime(loans[column])
    for column in ["GrossApproval", "GrossChargeOffAmount", "ApprovalFY"]:
        loans[column] = pd.to_numeric(loans[column])

    print(f"{total:,} rows, {total - unique:,} exact repeats removed, {len(loans):,} funded loans")
    return loans, as_of


def has_full_history(fiscal_year, years, as_of):
    """True if every loan in a vintage is at least this many years old."""
    last_approval = pd.Timestamp(fiscal_year, 9, 30)  # fiscal years end September 30
    return last_approval + pd.DateOffset(years=years) <= as_of


def add_measures(loans):
    """Add the default flags and the groups the app compares."""
    deadline = loans["ApprovalDate"] + pd.DateOffset(years=WINDOW_YEARS)
    loans["fiscal_year"] = loans["ApprovalFY"]
    loans["charged_off"] = loans["LoanStatus"] == "CHGOFF"
    loans["default_5yr"] = loans["charged_off"] & (loans["ChargeOffDate"] <= deadline)
    loans["loss_5yr"] = loans["GrossChargeOffAmount"].where(loans["default_5yr"], 0)
    loans["defaulted_dollars"] = loans["GrossApproval"].where(loans["default_5yr"], 0)

    loans["Industry"] = loans["NaicsCode"].str[:2].map(SECTORS).fillna("Not reported")
    loans["State"] = loans["ProjectState"].map(STATES).fillna("Other or not reported")
    loans["Loan size"] = pd.cut(
        loans["GrossApproval"], SIZE_LIMITS, labels=SIZE_LABELS
    ).astype(object).fillna("Not reported")
    loans["Loan type"] = loans["RevolverStatus"].map({"N": "Term loan", "Y": "Line of credit"})
    return loans


def summarize(groups):
    return groups.agg(
        loans=("default_5yr", "size"),
        defaults_5yr=("default_5yr", "sum"),
        charged_off_ever=("charged_off", "sum"),
        approved_dollars=("GrossApproval", "sum"),
        loss_dollars_5yr=("loss_5yr", "sum"),
        defaulted_dollars=("defaulted_dollars", "sum"),
    ).round(0).astype("int64").reset_index()


def build_curves(loans, as_of):
    """Cumulative default rate of each vintage at 1, 2, 3... years after approval."""
    rows = []
    for fiscal_year, vintage in loans.groupby("fiscal_year"):
        for years in range(1, MAX_CURVE_YEARS + 1):
            if not has_full_history(fiscal_year, years, as_of):
                break
            deadline = vintage["ApprovalDate"] + pd.DateOffset(years=years)
            defaults = (vintage["charged_off"] & (vintage["ChargeOffDate"] <= deadline)).sum()
            rows.append((fiscal_year, years, len(vintage), defaults))
    return pd.DataFrame(rows, columns=["fiscal_year", "years_since_approval", "loans", "defaults"])


def main():
    loans, as_of = load_loans()
    loans = add_measures(loans)
    curves = build_curves(loans, as_of)

    full_history = [
        year for year in loans["fiscal_year"].unique()
        if has_full_history(year, WINDOW_YEARS, as_of)
    ]
    mature = loans[loans["fiscal_year"].isin(full_history)]
    vintages = summarize(mature.groupby("fiscal_year"))
    vintages.insert(0, "as_of", as_of.date())

    segments = pd.concat(
        summarize(mature.groupby(["fiscal_year", column]))
        .rename(columns={column: "category"})
        .assign(dimension=column)
        for column in ["Industry", "State", "Loan size", "Loan type"]
    )
    segments = segments[
        ["dimension", "category", "fiscal_year", "loans", "defaults_5yr",
         "approved_dollars", "loss_dollars_5yr"]
    ]

    # One row per combination of industry, state and loan size, for the lookup.
    lookup = pd.concat(
        summarize(
            mature[mature["fiscal_year"] >= start].groupby(["Industry", "State", "Loan size"])
        ).assign(start_year=start)
        for start in LOOKUP_START_YEARS
    ).drop(columns="charged_off_ever")

    # Every breakdown must add back up to the same loans.
    for name, table in segments.groupby("dimension"):
        if table["loans"].sum() != len(mature):
            raise SystemExit(f"The {name} breakdown does not add up to the total.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tables = {"sba_vintages": vintages, "sba_curves": curves, "sba_segments": segments,
              "sba_lookup": lookup}
    for name, table in tables.items():
        path = OUT_DIR / f"{name}.csv"
        table.to_csv(path, index=False, lineterminator="\n")
        print(f"Saved {path.name}: {len(table):,} rows, {path.stat().st_size / 1024:,.0f} KB")


if __name__ == "__main__":
    main()
