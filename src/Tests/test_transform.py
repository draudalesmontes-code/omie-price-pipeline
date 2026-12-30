from datetime import date

import pandas as pd
import pytest

from transform import (add_timestamp, expected_periods, missing_dates, parse_file,
                       quality_problems, validate)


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


# ---------- period range + quality gate ----------
def test_validate_rejects_period_past_end_of_day():
    clean, rejects = validate(make_prices([96, 97], [200.0, 200.0]))
    assert list(clean["period"]) == [96]
    assert rejects.iloc[0]["reason"] == "bad_period;"


def test_validate_rejects_period_zero():
    clean, rejects = validate(make_prices([0, 1], [200.0, 200.0]))
    assert list(clean["period"]) == [1]


def test_quality_gate_passes_complete_day():
    df = make_prices(list(range(1, 97)), [200.0] * 96)
    clean, rejects = validate(df)
    assert quality_problems(df, rejects) == []


def test_quality_gate_flags_short_day():
    df = make_prices(list(range(1, 96)), [200.0] * 95)
    clean, rejects = validate(df)
    assert quality_problems(df, rejects) == ["2026-12-10: 95 rows, expected 96"]


def test_quality_gate_flags_rejects():
    df = make_prices(list(range(1, 97)), [200.0] * 95 + [9999.0])
    clean, rejects = validate(df)
    assert any("rejected rows" in p for p in quality_problems(df, rejects))


def test_quality_gate_catches_period_1_swapped_for_97():
    """The audit's scenario: a full day where period 1 was replaced by 97."""
    df = make_prices(list(range(2, 97)) + [97], [200.0] * 96)
    clean, rejects = validate(df)
    assert list(rejects["period"]) == [97]
    assert quality_problems(df, rejects)


def test_validate_accepts_price_at_current_floor():
    clean, rejects = validate(make_prices([1, 2], [-600.0, -600.1]))
    assert list(clean["period"]) == [1]
