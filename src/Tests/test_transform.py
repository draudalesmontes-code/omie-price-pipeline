from datetime import date

import pandas as pd
import pytest

import transform
from transform import (add_timestamp, expected_periods, missing_dates, parse_file,
                       quality_problems, validate)

NORMAL_DAY, SPRING_FORWARD, FALL_BACK = "2026-12-10", "2026-03-29", "2026-10-25"


# ---------- helpers ----------
@pytest.fixture
def raw_file(tmp_path):
    f = tmp_path / "marginalpdbc_20261210.csv"
    f.write_text("MARGINALPDBC;\n2026;12;10;1;245,5;234,1;\n2026;12;10;2;240.0;230.0;\n*\n")
    return f


def make_raw(periods, prices_es=200.0, day=NORMAL_DAY):
    """A frame shaped like parse_file's output, before add_timestamp."""
    d = pd.Timestamp(day)
    return pd.DataFrame({"year": d.year, "month": d.month, "day": d.day,
                         "period": periods, "price_pt": 200.0, "price_es": prices_es})


def make_prices(periods, prices_es=200.0, day=NORMAL_DAY):
    return add_timestamp(make_raw(periods, prices_es, day))


def make_days(days):
    """Several days in one frame, timestamped together the way transform.main does.
    `days` maps a date string to its list of periods."""
    raw = pd.concat([make_raw(periods, day=d) for d, periods in days.items()], ignore_index=True)
    return add_timestamp(raw)


def run_checks(df):
    """validate + quality gate on the same frame, as transform.main does."""
    clean, rejects = validate(df)
    return clean, rejects, quality_problems(df, rejects)


def write_raw(folder, day, periods):
    """Write an OMIE-style marginalpdbc file for one day."""
    d = pd.Timestamp(day)
    lines = ["MARGINALPDBC;"]
    lines += [f"{d.year};{d.month:02d};{d.day:02d};{p};200,0;210,5;" for p in periods]
    lines.append("*")
    (folder / f"marginalpdbc_{d:%Y%m%d}.csv").write_text("\n".join(lines) + "\n")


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


# ---------- DST days: validate + quality gate end to end ----------
@pytest.mark.parametrize("day, n", [(NORMAL_DAY, 96), (SPRING_FORWARD, 92), (FALL_BACK, 100)])
def test_full_day_passes_validation_and_gate(day, n):
    clean, rejects, problems = run_checks(make_prices(list(range(1, n + 1)), day=day))
    assert rejects.empty
    assert len(clean) == n
    assert problems == []


def test_fall_back_day_accepts_periods_97_to_100():
    clean, rejects, problems = run_checks(make_prices(list(range(1, 101)), day=FALL_BACK))
    assert set(range(97, 101)) <= set(clean["period"])


@pytest.mark.parametrize("days", [
    {"2026-03-28": range(1, 97), SPRING_FORWARD: range(1, 93), "2026-03-30": range(1, 97)},
    {"2026-10-24": range(1, 97), FALL_BACK: range(1, 101), "2026-10-26": range(1, 97)},
])
def test_multi_day_frame_across_dst_passes(days):
    days = {d: list(p) for d, p in days.items()}
    clean, rejects, problems = run_checks(make_days(days))
    assert rejects.empty
    assert len(clean) == sum(len(p) for p in days.values())
    assert problems == []


@pytest.mark.parametrize("day, n", [(SPRING_FORWARD, 92), (FALL_BACK, 100)])
def test_dst_day_timestamps_are_unique_and_fill_the_day(day, n):
    """Repeated/skipped local hours must still give one distinct instant per period."""
    df = make_prices(list(range(1, n + 1)), day=day)
    starts = df["delivery_start"]
    assert starts.is_unique and starts.is_monotonic_increasing
    next_midnight = (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize(transform.TZ)
    assert starts.iloc[-1] + pd.Timedelta(minutes=15) == next_midnight


@pytest.mark.parametrize("day, n", [(SPRING_FORWARD, 92), (FALL_BACK, 100)])
def test_period_past_end_of_dst_day_is_blocked(day, n):
    df = make_prices(list(range(1, n + 2)), day=day)
    clean, rejects, problems = run_checks(df)
    assert list(rejects["period"]) == [n + 1]
    assert rejects.iloc[0]["reason"] == "bad_period;"
    assert list(clean["period"]) == list(range(1, n + 1))
    assert f"{day}: {n + 1} rows, expected {n}" in problems
    assert any("rejected rows" in p for p in problems)


@pytest.mark.parametrize("day, n", [(SPRING_FORWARD, 92), (FALL_BACK, 100)])
def test_missing_period_inside_dst_day_is_blocked(day, n):
    df = make_prices([p for p in range(1, n + 1) if p != 10], day=day)
    clean, rejects, problems = run_checks(df)
    assert rejects.empty
    assert problems == [f"{day}: {n - 1} rows, expected {n}"]


def test_spring_forward_day_with_96_rows_is_blocked():
    df = make_prices(list(range(1, 97)), day=SPRING_FORWARD)
    clean, rejects, problems = run_checks(df)
    assert list(rejects["period"]) == [93, 94, 95, 96]
    assert (rejects["reason"] == "bad_period;").all()
    assert f"{SPRING_FORWARD}: 96 rows, expected 92" in problems
    assert any("4 rejected rows" in p for p in problems)


def test_fall_back_day_with_only_96_rows_is_blocked():
    df = make_prices(list(range(1, 97)), day=FALL_BACK)
    clean, rejects, problems = run_checks(df)
    assert rejects.empty  # every period 1..96 is legal on a 100-period day...
    assert problems == [f"{FALL_BACK}: 96 rows, expected 100"]  # ...but the count is short


@pytest.mark.parametrize("day, n", [(SPRING_FORWARD, 92), (FALL_BACK, 100)])
def test_duplicate_period_on_dst_day_is_blocked(day, n):
    df = make_prices(list(range(1, n + 1)) + [50], day=day)
    clean, rejects, problems = run_checks(df)
    assert list(rejects["period"]) == [50, 50]
    assert (rejects["reason"] == "duplicate;").all()
    assert f"{day}: {n + 1} rows, expected {n}" in problems
    assert any("rejected rows" in p for p in problems)


# ---------- transform.main on DST data ----------
@pytest.fixture
def pipeline_dirs(tmp_path, monkeypatch):
    raw, clean, rejects = tmp_path / "raw", tmp_path / "clean", tmp_path / "rejects"
    raw.mkdir()
    monkeypatch.setattr(transform, "RAW_DIR", raw)
    monkeypatch.setattr(transform, "CLEAN_DIR", clean)
    monkeypatch.setattr(transform, "REJECT_DIR", rejects)
    return raw, clean, rejects


def test_main_passes_gate_on_valid_dst_days(pipeline_dirs, capsys):
    raw, clean_dir, _ = pipeline_dirs
    write_raw(raw, "2026-10-24", range(1, 97))
    write_raw(raw, FALL_BACK, range(1, 101))
    transform.main()
    out = capsys.readouterr().out
    assert "clean=196 rejects=0" in out
    assert "quality gate passed" in out
    assert len(pd.read_csv(clean_dir / "prices.csv")) == 196


@pytest.mark.parametrize("day, periods", [
    (SPRING_FORWARD, range(1, 97)),   # 96 rows on a 92-period day
    (FALL_BACK, range(1, 97)),        # 96 rows on a 100-period day
    (SPRING_FORWARD, range(1, 94)),   # period 93 on a 92-period day
    (FALL_BACK, range(1, 102)),       # period 101 on a 100-period day
])
def test_main_fails_gate_on_bad_dst_day(pipeline_dirs, capsys, day, periods):
    raw, _, _ = pipeline_dirs
    write_raw(raw, day, periods)
    with pytest.raises(SystemExit) as exc:
        transform.main()
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert "QUALITY GATE FAILED" in out
    assert "quality gate passed" not in out
