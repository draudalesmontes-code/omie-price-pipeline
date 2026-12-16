from datetime import date

import pandas as pd
import pytest

from transform import add_timestamp, expected_periods, missing_dates, parse_file, validate


# ---------- helpers ----------
@pytest.fixture
def raw_file(tmp_path):
    f = tmp_path / "marginalpdbc_20261210.csv"
    f.write_text("MARGINALPDBC;\n2026;12;10;1;245,5;234,1;\n2026;12;10;2;240.0;230.0;\n*\n")
    return f


def make_prices(periods, prices_es):
    df = pd.DataFrame({"year": 2026, "month": 12, "day": 10,
                       "period": periods, "price_pt": 200.0, "price_es": prices_es})
    return add_timestamp(df)


# ---------- parse_file ----------
def test_parse_skips_header_and_end_marker(raw_file):
    assert len(parse_file(raw_file)) == 2


def test_parse_reads_decimal_comma(raw_file):
    assert parse_file(raw_file).loc[0, "price_es"] == 234.1


# ---------- expected_periods ----------
@pytest.mark.parametrize("day, n", [("2026-12-10", 96), ("2026-03-29", 92), ("2026-10-25", 100)])
def test_expected_periods(day, n):
    assert expected_periods(pd.Timestamp(day)) == n


# ---------- validate ----------
def test_validate_keeps_good_row():
    clean, rejects = validate(make_prices([1], [210.5]))
    assert len(clean) == 1


def test_validate_rejects_missing_price():
    clean, rejects = validate(make_prices([1], [None]))
    assert "missing_es" in rejects.iloc[0]["reason"]


def test_validate_rejects_out_of_range():
    clean, rejects = validate(make_prices([1], [9999.0]))
    assert "out_of_range" in rejects.iloc[0]["reason"]


def test_validate_rejects_both_duplicates():
    clean, rejects = validate(make_prices([3, 3], [210.0, 210.0]))
    assert len(rejects) == 2


def test_missing_dates_finds_gap():
    df = pd.DataFrame({"delivery_date": [date(2026, 12, 15), date(2026, 12, 17)]})
    assert missing_dates(df, "2026-12-15", "2026-12-17") == [date(2026, 12, 16)]


def test_missing_dates_empty_when_complete():
    df = pd.DataFrame({"delivery_date": [date(2026, 12, 15), date(2026, 12, 16)]})
    assert missing_dates(df, "2026-12-15", "2026-12-16") == []
