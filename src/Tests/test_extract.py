from datetime import date

import pytest

import extract


class FakeResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


@pytest.fixture
def fake_get(monkeypatch, tmp_path):
    """Point RAW_DIR at a temp folder and replace requests.get so no real download happens."""
    monkeypatch.setattr(extract, "RAW_DIR", tmp_path)
    calls = []

    def install(text):
        def fake(url, timeout):
            calls.append(url)
            return FakeResponse(text)
        monkeypatch.setattr(extract.requests, "get", fake)
        return calls
    return install


def test_extract_saves_valid_file(fake_get, tmp_path):
    fake_get("MARGINALPDBC;\n2026;12;10;1;245.5;234.1;\n*\n")
    extract.download_day(date(2026, 12, 10))
    assert (tmp_path / "marginalpdbc_20261210.csv").exists()


def test_extract_rejects_error_page(fake_get):
    fake_get("<html>File not found</html>")
    with pytest.raises(ValueError):
        extract.download_day(date(2026, 12, 10))


def test_extract_skips_existing_file(fake_get, tmp_path):
    (tmp_path / "marginalpdbc_20261210.csv").write_text("already here")
    calls = fake_get("MARGINALPDBC;\n")
    extract.download_day(date(2026, 12, 10))
    assert calls == []         


# ---------- CLI ----------
def test_main_single_day_defaults_end_to_start(fake_get):
    calls = fake_get("MARGINALPDBC;\n")
    assert extract.main(["2026-12-10"]) == 0
    assert len(calls) == 1


def test_main_keeps_going_after_a_bad_day_and_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "RAW_DIR", tmp_path)
    def fake(url, timeout):
        return FakeResponse("<html>not yet</html>" if "20261211" in url else "MARGINALPDBC;\n")
    monkeypatch.setattr(extract.requests, "get", fake)
    assert extract.main(["2026-12-10", "2026-12-12"]) == 1
    assert sorted(f.name for f in tmp_path.iterdir()) == [
        "marginalpdbc_20261210.csv", "marginalpdbc_20261212.csv"]


# ---------- corrections ----------
def test_refresh_replaces_corrected_file(fake_get, tmp_path):
    f = tmp_path / "marginalpdbc_20261210.csv"
    f.write_text("MARGINALPDBC;\nold\n")
    fake_get("MARGINALPDBC;\nnew\n")
    extract.download_day(date(2026, 12, 10), refresh=True)
    assert f.read_text() == "MARGINALPDBC;\nnew\n"


def test_refresh_keeps_good_file_when_omie_returns_error(fake_get, tmp_path):
    f = tmp_path / "marginalpdbc_20261210.csv"
    f.write_text("MARGINALPDBC;\ngood\n")
    fake_get("<html>down</html>")
    with pytest.raises(ValueError):
        extract.download_day(date(2026, 12, 10), refresh=True)
    assert f.read_text() == "MARGINALPDBC;\ngood\n"
