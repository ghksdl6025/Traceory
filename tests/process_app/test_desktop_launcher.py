from pathlib import Path

from process_app.desktop import (
    bundle_root,
    find_free_port,
    show_startup_error,
    user_data_dir,
)


def test_desktop_launcher_uses_local_app_data(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert user_data_dir() == tmp_path / "AgenticProcessAnalyst"
    assert bundle_root().is_dir()
    assert isinstance(find_free_port(), int)


def test_desktop_launcher_records_startup_errors(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr("ctypes.windll", None)

    show_startup_error(RuntimeError("desktop startup failed"))

    error_log = tmp_path / "AgenticProcessAnalyst" / "startup-error.log"
    assert "RuntimeError: desktop startup failed" in error_log.read_text(encoding="utf-8")
