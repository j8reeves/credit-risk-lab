"""Download two lending indicators from FRED, the Federal Reserve's free data site.

Run from the project folder with: python scripts/download_fred.py
No API key is needed. The bank survey is updated every 3 months.
"""

from pathlib import Path

import pandas as pd

OUT_FILE = Path(__file__).resolve().parent.parent / "data" / "processed" / "lending_conditions.csv"
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"

SERIES = {
    # Share of banks tightening standards on loans to small firms, minus the share easing.
    "bank_standards": "DRTSCIS",
    # The base rate that many small business loans are priced from.
    "prime_rate": "DPRIME",
}


def latest(code):
    """Return the date and value of the newest reading."""
    table = pd.read_csv(URL.format(code), na_values=".").dropna()
    row = table.iloc[-1]
    return row["observation_date"], float(row[code])


def main():
    rows = [(name, *latest(code)) for name, code in SERIES.items()]
    table = pd.DataFrame(rows, columns=["name", "date", "value"])
    table.to_csv(OUT_FILE, index=False, lineterminator="\n")
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
