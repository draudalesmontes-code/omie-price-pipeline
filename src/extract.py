import sys
from datetime import date, timedelta
from pathlib import Path

import requests

URL = ("https://www.omie.es/es/file-download?parents%5B0%5D=marginalpdbc"
       "&filename=marginalpdbc_{d:%Y%m%d}.1")
RAW_DIR = Path("data/raw")

def download_day(d: date) -> Path:
    out = RAW_DIR / f"marginalpdbc_{d:%Y%m%d}.csv"
    if out.exists():
        print(f"skip {d}")
        return out
    r = requests.get(URL.format(d=d), timeout=30)
    r.raise_for_status()
    if not r.text.startswith("MARGINALPDBC"):
        raise ValueError(f"Invalid file for {d}")
    out.write_text(r.text)
    print(f"saved({out})")
    return out



def main(start: str, last: str):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    d, last = date.fromisoformat(start), date.fromisoformat(last)
    while d <= last:
        download_day(d)
        d += timedelta(days=1)

if __name__ == "__main__":
    main(sys.argv[1],sys.argv[2])