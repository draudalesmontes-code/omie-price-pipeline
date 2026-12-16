from pathlib import Path
import pandas as pd


RAW_DIR, CLEAN_DIR, REJECT_DIR = Path("data/raw"), Path("data/clean"), Path("data/rejects")
TZ = "Europe/Madrid"
MIN_PRICE, MAX_PRICE = -500, 4000 


def parse_file(path:Path) ->pd.DataFrame:
    lines = path.read_text().splitlines()
    rows = [l.rstrip(";").split(';') for l in lines if l and l[0].isdigit()]
    df = pd.DataFrame(rows,columns=["year","month","day","period","price_pt","price_es"])
    for c in ["year", "month", "day", "period"]:
        df[c] = df[c].astype(int)
    for c in ["price_pt","price_es"]:
        df[c] = pd.to_numeric(df[c].str.replace(",","."),errors="coerce")
    return df

def expected_periods(day:pd.Timestamp) -> int:
    start = day.tz_localize(TZ)
    end = (day + pd.Timedelta(days=1)).tz_localize(TZ)
    return int((end-start)/pd.Timedelta(minutes=15))

def add_timestamp(df: pd.DataFrame) -> pd.DataFrame:
    day = pd.to_datetime(df[["year","month","day"]])
    midnight_utc = day.dt.tz_localize(TZ).dt.tz_convert("UTC")
    df["delivery_start"] = (midnight_utc + (df["period"]-1)*pd.Timedelta(minutes=15)).dt.tz_convert(TZ)
    df["delivery_date"] = day.dt.date
    return df

def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    missing_es = df["price_es"].isna()
    missing_pt = df["price_pt"].isna()
    out_of_range = ~df["price_es"].between(MIN_PRICE, MAX_PRICE) | ~df["price_pt"].between(MIN_PRICE, MAX_PRICE)
    duplicate = df.duplicated(["delivery_date","period"], keep=False)

    bad = missing_es | missing_pt | out_of_range | duplicate

    df = df.copy()
    df["reason"] = ""
    df.loc[missing_es,   "reason"] += "missing_es;"
    df.loc[missing_pt,   "reason"] += "missing_pt;"
    df.loc[out_of_range, "reason"] += "out_of_range;"
    df.loc[duplicate,    "reason"] += "duplicate;"

    clean   = df[~bad].drop(columns="reason") 
    rejects = df[bad] 
    return clean, rejects


def missing_dates(df: pd.DataFrame, start, end) -> list:
    """Dates between start and end (inclusive) with no rows in df."""
    expected = set(pd.date_range(start, end, freq="D").date)
    present = set(df["delivery_date"])
    return sorted(expected - present)


def main() -> None:
    CLEAN_DIR.mkdir(parents=True,exist_ok=True)
    REJECT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.concat([parse_file(p) for p in sorted(RAW_DIR.glob("marginalpdbc_*.csv"))], ignore_index=True)
    df = add_timestamp(df)

    gaps = missing_dates(df, df["delivery_date"].min(), df["delivery_date"].max())
    if gaps:
        print(f"WARNING missing dates: {gaps}")

    for d, n in df.groupby("delivery_date").size().items():
        exp = expected_periods(pd.Timestamp(d))
        status = "OK" if n == exp else "MISMATCH"
        print(f"{d}: {n} rows, expected {exp} {status}")

    clean, rejects = validate(df)
    clean.to_csv(CLEAN_DIR / "prices.csv", index=False)
    rejects.to_csv(REJECT_DIR / "rejects.csv", index=False)
    print(f"clean={len(clean)} rejects={len(rejects)}")



if __name__  == "__main__":
    main()