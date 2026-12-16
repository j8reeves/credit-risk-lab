# Credit Risk Lab

A Streamlit website for exploring credit risk, starting with defaults on SBA 7(a) small business loans.

**Live site:** https://credit-risk-labs.streamlit.app/

**Status:** the SBA loan analysis is built. The company and credit cycle sections are planned.

## Sections

- **Find a Lender:** typical terms and the most active lenders for a state, industry, and loan size
- **Lookup:** default and loss rates for an industry, state, and loan size
- **Trends:** default rates by approval year and loan age
- **Compare:** default rates by industry, state, loan size, or loan type
- **About:** method, limitations, and source
- **Planned:** Company Credit Snapshot (SEC EDGAR) and Credit Cycle Monitor (FRED)

## Method

Loans are grouped by the fiscal year they were approved (vintage analysis). A loan counts as a default if it was charged off within 2 or 5 years of approval, depending on the view. Only years old enough to have the full window are compared: through fiscal year 2024 for 2 years, and 2021 for 5 years. Cancelled and undisbursed loans are left out.

Banks usually define default as 90 or more days past due, but the SBA does not publish missed payments, so charge-off is used instead.

Source: [SBA 7(a) and 504 FOIA data](https://data.sba.gov/dataset/7a-504-foia), updated quarterly.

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
```
