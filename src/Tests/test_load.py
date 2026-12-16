from load import upload_folder


class FakeContainer:
    """Stands in for Azure's ContainerClient and records what would be uploaded."""
    def __init__(self):
        self.uploads = {}

    def upload_blob(self, name, data, overwrite):
        self.uploads[name] = {"bytes": data.read(), "overwrite": overwrite}


def test_load_adds_prefix_to_blob_name(tmp_path):
    (tmp_path / "prices.csv").write_text("a,b\n1,2\n")
    container = FakeContainer()
    upload_folder(container, tmp_path, "clean")
    assert list(container.uploads) == ["clean/prices.csv"]


def test_load_uploads_only_csv_files(tmp_path):
    (tmp_path / "prices.csv").write_text("a\n")
    (tmp_path / "notes.txt").write_text("ignore me")
    container = FakeContainer()
    upload_folder(container, tmp_path, "clean")
    assert "clean/notes.txt" not in container.uploads


def test_load_uploads_file_bytes_unchanged(tmp_path):
    (tmp_path / "prices.csv").write_bytes(b"price\n234,1\n")
    container = FakeContainer()
    upload_folder(container, tmp_path, "raw")
    assert container.uploads["raw/prices.csv"]["bytes"] == b"price\n234,1\n"


def test_load_overwrites_so_reruns_are_safe(tmp_path):
    (tmp_path / "prices.csv").write_text("a\n")
    container = FakeContainer()
    upload_folder(container, tmp_path, "clean")
    assert container.uploads["clean/prices.csv"]["overwrite"] is True