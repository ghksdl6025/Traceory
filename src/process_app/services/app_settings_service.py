import base64
import ctypes
import json
import os
from ctypes import wintypes
from typing import Any

from process_app.config import settings
from process_app.schemas.api_settings import AppSettingsResponse, AppSettingsUpdateRequest
from process_app.storage.file_store import write_json_atomic
from process_app.version import __version__


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


class AppSettingsService:
    def get(self) -> AppSettingsResponse:
        data = self._read()
        key = self.get_openai_api_key()
        return AppSettingsResponse(
            app_version=__version__,
            openai_api_key_configured=bool(key),
            openai_model=data.get("openai_model") or settings.openai_model,
            openai_model_choices=settings.openai_model_choices,
            encryption="windows_dpapi",
        )

    def update(self, request: AppSettingsUpdateRequest) -> AppSettingsResponse:
        data = self._read()
        if request.openai_model:
            data["openai_model"] = request.openai_model.strip()
        if request.clear_openai_api_key:
            data.pop("openai_api_key_dpapi", None)
            os.environ.pop("OPENAI_API_KEY", None)
        elif request.openai_api_key:
            data["openai_api_key_dpapi"] = _protect(request.openai_api_key.strip())
            os.environ["OPENAI_API_KEY"] = request.openai_api_key.strip()
        self._write(data)
        return self.get()

    def get_openai_api_key(self) -> str | None:
        if settings.openai_api_key:
            return settings.openai_api_key
        data = self._read()
        encrypted = data.get("openai_api_key_dpapi")
        if not encrypted:
            return None
        key = _unprotect(encrypted)
        os.environ["OPENAI_API_KEY"] = key
        return key

    def get_openai_model(self) -> str:
        return self._read().get("openai_model") or settings.openai_model

    def _read(self) -> dict[str, Any]:
        if not settings.app_settings_path.exists():
            return {}
        return json.loads(settings.app_settings_path.read_text(encoding="utf-8"))

    def _write(self, data: dict[str, Any]) -> None:
        write_json_atomic(settings.app_settings_path, data)


def _protect(value: str) -> str:
    data = value.encode("utf-8")
    buffer = ctypes.create_string_buffer(data)
    in_blob = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    ):
        raise RuntimeError("Could not encrypt API key with Windows DPAPI.")
    try:
        encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return base64.b64encode(encrypted).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)


def _unprotect(value: str) -> str:
    data = base64.b64decode(value)
    buffer = ctypes.create_string_buffer(data)
    in_blob = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(out_blob),
    ):
        raise RuntimeError("Could not decrypt API key with Windows DPAPI.")
    try:
        decrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return decrypted.decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)
