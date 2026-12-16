# Credit Risk Lab

A Streamlit website for exploring credit risk, starting with defaults on SBA 7(a) small business loans.

**Status:** early setup. The tabs are placeholders.

## Tabs

- **Small Business Loans:** SBA 7(a) loan defaults
- **Company Credit Snapshot:** planned, using SEC EDGAR filings
- **Credit Cycle Monitor:** planned, using FRED economic data

## Run it locally (Windows PowerShell)

Requires Python 3.12. On a Windows ARM64 laptop, use the x64 build (`py install 3.12-64`), because `pyarrow` has no Windows ARM64 package on PyPI.

```powershell
py -3.12-64 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```
