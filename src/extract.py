import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import requests

URL = ("https://www.omie.es/es/file-download?parents%5B0%5D=marginalpdbc"
       "&filename=marginalpdbc_{d:%Y%m%d}.1")
RAW_DIR = Path("data/raw")

def download_day(d: date, refresh: bool = False) -> Path:
    """Save one day's file. With refresh, re-download an existing file and replace it
    if OMIE has published different content (a correction). An invalid response never
    overwrites a file we already have."""
    out = RAW_DIR / f"marginalpdbc_{d:%Y%m%d}.csv"
    if out.exists() and not refresh:
        print(f"skip {d}")
        return out
    r = requests.get(URL.format(d=d), timeout=30)
    r.raise_for_status()
    if not r.text.startswith("MARGINALPDBC"):
        raise ValueError(f"Invalid file for {d}")
    if out.exists():
        if out.read_text() == r.text:
            print(f"unchanged {d}")
            return out
        out.write_text(r.text)
        print(f"updated({out})")
        return out
    out.write_text(r.text)
    print(f"saved({out})")
    return out



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download OMIE day-ahead marginal price files. Days already on disk are skipped.")
    parser.add_argument("start", type=date.fromisoformat, help="first day, YYYY-MM-DD")
    parser.add_argument("end", type=date.fromisoformat, nargs="?",
                        help="last day, inclusive (default: same as start)")
    parser.add_argument("--refresh", action="store_true",
                        help="re-download days already on disk and replace them if OMIE corrected them")
    args = parser.parse_args(argv)
    end = args.end or args.start
    if end < args.start:
        parser.error("end is before start")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    d = args.start
    while d <= end:
        try:
            download_day(d, refresh=args.refresh)
        except Exception as e:
            print(f"FAILED {d}: {e}")
            failed.append(d)
        d += timedelta(days=1)

    if failed:
        print(f"{len(failed)} day(s) failed: {', '.join(map(str, failed))}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())