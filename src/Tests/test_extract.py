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