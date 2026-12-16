"""Download the SBA's public 7(a) loan files into data/raw/.

Run from the project folder with: python scripts/download_sba.py

The SBA republishes these files every quarter with a new date in each name,
so this script reads the current links from the dataset page. Files that are
already downloaded are skipped.
"""

import re
from pathlib import Path
from urllib.parse import urljoin

import requests

PAGE_URL = "https://data.sba.gov/dataset/7a-504-foia"
RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
EXPECTED_LOAN_FILES = 4  # FY1991-99, FY2000-09, FY2010-19, FY2020-present
CHUNK_BYTES = 1024 * 1024
TIMEOUT_SECONDS = 60


def find_links(html):
    """Return the 7(a) loan file links and the data dictionary link."""
    links = {urljoin(PAGE_URL, link) for link in re.findall(r'href="([^"]+)"', html)}
    loans = sorted(link for link in links if re.search(r"/FOIA_7a_[^/]*\.csv$", link))
    dictionary = sorted(link for link in links if re.search(r"dictionary[^/]*\.xlsx$", link))

    if len(loans) != EXPECTED_LOAN_FILES or len(dictionary) != 1:
        raise SystemExit(
            f"Expected {EXPECTED_LOAN_FILES} loan files and 1 dictionary, but found "
            f"{len(loans)} and {len(dictionary)}. The SBA page may have changed: {PAGE_URL}"
        )
    return loans + dictionary


def download(url):
    """Download one file, unless a complete copy is already here."""
    target = RAW_DIR / url.rsplit("/", 1)[-1]

    # Ask for the file uncompressed so its size matches the size the SBA reports.
    headers = {"Accept-Encoding": "identity"}
    with requests.get(url, headers=headers, stream=True, timeout=TIMEOUT_SECONDS) as response:
        response.raise_for_status()
        size = int(response.headers["Content-Length"])

        if target.exists() and target.stat().st_size == size:
            print(f"Already have {target.name}")
            return

        print(f"Downloading {target.name} ({size / 1e6:,.1f} MB)")
        # Use a temporary name until the download finishes, so that a
        # half-finished file is never mistaken for a complete one.
        partial = target.with_name(target.name + ".part")
        with partial.open("wb") as file:
            for chunk in response.iter_content(CHUNK_BYTES):
                file.write(chunk)

    if partial.stat().st_size != size:
        raise SystemExit(f"{target.name} did not download completely. Run the script again.")
    partial.replace(target)


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    page = requests.get(PAGE_URL, timeout=TIMEOUT_SECONDS)
    page.raise_for_status()
    for url in find_links(page.text):
        download(url)
    print(f"Done. Files are in {RAW_DIR}")


if __name__ == "__main__":
    main()
