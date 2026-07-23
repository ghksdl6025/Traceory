from process_app.storage.file_store import JsonFileStore


def test_json_file_store_writes_and_deletes_without_temp_leftovers(tmp_path):
    path = tmp_path / "store.json"
    store = JsonFileStore(path)

    store.set("log-1", {"filename": "sample.csv"})

    assert store.get("log-1") == {"filename": "sample.csv"}
    assert not (tmp_path / "store.json.tmp").exists()

    assert store.delete("log-1") is True
    assert store.all() == {}
    assert not (tmp_path / "store.json.tmp").exists()
