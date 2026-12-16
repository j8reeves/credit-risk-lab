# Credit Risk Lab

A website that helps small business owners research SBA 7(a) loans: who lends, on what terms, and how often similar loans are charged off.

**Live site:** https://credit-risk-labs.streamlit.app/

## Sections

- **Find a Lender:** typical terms and the most active lenders for a state, industry, and loan size
- **Lender Profile:** one lender's loans per year, typical loan amount, top industries, and charge-off rate
- **Lending Conditions:** whether banks are tightening or easing small business lending, and the prime rate
- **Loan Risk:** charge-off rates for similar loans, within 2 or 5 years
- **About:** what the data covers, sources, and contact details

## Method

Loans are grouped by the fiscal year they were approved (vintage analysis). The charge-off rate is the share charged off within 2 or 5 years of approval, depending on the view. Only years old enough to have the full window are compared: through fiscal year 2024 for 2 years, and 2021 for 5 years. Cancelled and undisbursed loans are left out.

Banks usually define default as 90 or more days past due, but the SBA does not publish missed payments, so charge-off is used instead.

Source: [SBA 7(a) and 504 FOIA data](https://data.sba.gov/dataset/7a-504-foia), updated quarterly, and [FRED](https://fred.stlouisfed.org/series/DRTSCIS).

## Run it locally (Windows PowerShell)

Requires Python 3.12. On a Windows ARM64 laptop, use the x64 build (`py install 3.12-64`), because `pyarrow` has no Windows ARM64 package on PyPI.

```powershell
py -3.12-64 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

## Refresh the data

The app uses the small tables in `data/processed/`. To rebuild them from the SBA's files (about 900 MB), delete any older loan files in `data/raw/`, then run:

```powershell
python scripts/download_sba.py
python scripts/summarize_sba.py
python scripts/summarize_lenders.py
python scripts/download_fred.py
```
