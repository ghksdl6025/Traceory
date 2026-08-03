from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from typing import Any

from process_app.config import settings
from process_app.version import __version__


RELEASES_API_URL = "https://api.github.com/repos/ghksdl6025/Traceory/releases"
INSTALLER_PREFIX = "Traceory-Setup-"
_lock = threading.Lock()
# ponytail: one desktop user and one update at a time; use per-user jobs if this becomes a hosted service.
_download: dict[str, Any] = {"status": "idle", "progress": 0}


class UpdateService:
    def check(self) -> dict[str, Any]:
        release = max(_read_json(RELEASES_API_URL), key=lambda item: _version_tuple(str(item.get("tag_name", "")).lstrip("v")))
        tag = str(release.get("tag_name", "")).lstrip("v")
        assets = {asset["name"]: asset for asset in release.get("assets", [])}
        installer_name = f"{INSTALLER_PREFIX}{tag}.exe"
        checksum_name = f"{installer_name}.sha256"
        return {
            "current_version": __version__,
            "latest_version": tag,
            "is_preview": bool(release.get("prerelease")),
            "update_available": _version_tuple(tag) > _version_tuple(__version__),
            "release_name": release.get("name") or f"Traceory v{tag}",
            "release_notes": release.get("body") or "",
            "release_url": release.get("html_url") or "",
            "installer_url": (assets.get(installer_name) or {}).get("browser_download_url"),
            "checksum_url": (assets.get(checksum_name) or {}).get("browser_download_url"),
        }

    def start_download(self) -> dict[str, Any]:
        release = self.check()
        if not release["update_available"]:
            return self.status()
        if not release["installer_url"] or not release["checksum_url"]:
            raise RuntimeError("The latest release does not include an installer and checksum.")

        with _lock:
            if _download["status"] == "downloading":
                return dict(_download)
            _download.update(
                status="downloading",
                progress=0,
                version=release["latest_version"],
                message="Downloading update...",
                installer_path=None,
            )
        threading.Thread(target=_download_release, args=(release,), daemon=True).start()
        return self.status()

    def status(self) -> dict[str, Any]:
        with _lock:
            return {key: value for key, value in _download.items() if key != "installer_path"}

    def install(self) -> dict[str, Any]:
        with _lock:
            installer_path = _download.get("installer_path")
            if _download["status"] != "ready" or not installer_path:
                raise RuntimeError("The update is not ready to install.")
            _download.update(status="installing", message="Starting installer...")

        if not getattr(sys, "frozen", False):
            with _lock:
                _download.update(
                    status="ready",
                    message="Automatic installation is available in the packaged desktop app.",
                )
            return self.status()

        subprocess.Popen(
            [
                str(installer_path),
                "/SILENT",
                "/SUPPRESSMSGBOXES",
                "/CLOSEAPPLICATIONS",
                "/RESTARTAPPLICATIONS",
            ],
            close_fds=True,
        )
        threading.Thread(target=_exit_after_installer_launch, daemon=True).start()
        return self.status()


def _version_tuple(value: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in value.split("."))
    except ValueError:
        return (0,)


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Traceory-Updater"},
    )


def _read_json(url: str) -> list[dict[str, Any]]:
    with urllib.request.urlopen(_request(url), timeout=15) as response:
        return json.load(response)


def _download_release(release: dict[str, Any]) -> None:
    try:
        with urllib.request.urlopen(_request(release["checksum_url"]), timeout=30) as response:
            expected_hash = response.read().decode("ascii").split()[0].upper()

        updates_dir = settings.data_dir / "updates"
        updates_dir.mkdir(parents=True, exist_ok=True)
        installer = updates_dir / f"{INSTALLER_PREFIX}{release['latest_version']}.exe"
        partial = installer.with_suffix(".exe.part")
        digest = hashlib.sha256()

        with urllib.request.urlopen(_request(release["installer_url"]), timeout=60) as response:
            total = int(response.headers.get("Content-Length") or 0)
            downloaded = 0
            with partial.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    digest.update(chunk)
                    downloaded += len(chunk)
                    with _lock:
                        _download["progress"] = round(downloaded * 100 / total) if total else 0

        if digest.hexdigest().upper() != expected_hash:
            partial.unlink(missing_ok=True)
            raise RuntimeError("Downloaded installer checksum did not match the release checksum.")
        partial.replace(installer)
        with _lock:
            _download.update(
                status="ready",
                progress=100,
                message="Update ready to install.",
                installer_path=installer,
            )
    except Exception as exc:
        with _lock:
            _download.update(status="failed", message=str(exc))


def _exit_after_installer_launch() -> None:
    time.sleep(1)
    os._exit(0)
