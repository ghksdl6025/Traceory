import base64
import ctypes
import json
import os
from ctypes import wintypes
from typing import Any

from openai import OpenAI
from pydantic import BaseModel

from process_app.config import settings
from process_app.schemas.api_settings import AppSettingsResponse, AppSettingsUpdateRequest
from process_app.storage.file_store import write_json_atomic
from process_app.version import __version__


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


class AppSettingsService:
    def get(self) -> AppSettingsResponse:
        data = self._read()
        key = self._openai_api_key(data)
        provider = self._provider(data, key)
        return AppSettingsResponse(
            app_version=__version__,
            ai_provider=provider,
            ai_setup_complete=bool(data.get("ai_setup_complete")),
            ai_enabled=provider == "openai" and bool(key),
            openai_api_key_configured=bool(key),
            openai_model=data.get("openai_model") or settings.openai_model,
            openai_model_choices=settings.openai_model_choices,
            encryption="windows_dpapi",
        )

    def update(self, request: AppSettingsUpdateRequest) -> AppSettingsResponse:
        data = self._read()
        if request.ai_provider is not None:
            data["ai_provider"] = request.ai_provider
            if request.ai_provider != "openai":
                os.environ.pop("OPENAI_API_KEY", None)
        if request.ai_setup_complete is not None:
            data["ai_setup_complete"] = request.ai_setup_complete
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
        data = self._read()
        key = self._openai_api_key(data)
        if data.get("ai_setup_complete") and self._provider(data, key) != "openai":
            return None
        if key:
            os.environ["OPENAI_API_KEY"] = key
        return key

    def _openai_api_key(self, data: dict[str, Any]) -> str | None:
        if settings.openai_api_key:
            return settings.openai_api_key
        encrypted = data.get("openai_api_key_dpapi")
        if not encrypted:
            return None
        key = _unprotect(encrypted)
        os.environ["OPENAI_API_KEY"] = key
        return key

    def get_ai_provider(self) -> str:
        data = self._read()
        return self._provider(data, self._openai_api_key(data))

    def get_ai_model(self) -> str:
        return self.get_openai_model()

    def generate_text(self, prompt: str, *, timeout: float = 30.0) -> str:
        key = self.get_openai_api_key()
        if not key:
            return ""
        model = self.get_openai_model()
        return OpenAI(api_key=key, timeout=timeout, max_retries=0).responses.create(
            model=model,
            input=prompt,
            **({"reasoning": {"effort": "minimal"}} if model.startswith("gpt-5") else {}),
        ).output_text.strip()

    def generate_structured(
        self,
        prompt: str,
        schema: type[BaseModel],
        *,
        timeout: float = 30.0,
    ) -> str:
        key = self.get_openai_api_key()
        if not key:
            return ""
        model = self.get_openai_model()
        parsed = OpenAI(api_key=key, timeout=timeout, max_retries=0).responses.parse(
            model=model,
            input=prompt,
            text_format=schema,
            **({"reasoning": {"effort": "minimal"}} if model.startswith("gpt-5") else {}),
        ).output_parsed
        return parsed.model_dump_json() if parsed else ""

    def get_openai_model(self) -> str:
        return self._read().get("openai_model") or settings.openai_model

    @staticmethod
    def _provider(data: dict[str, Any], key: str | None) -> str:
        provider = data.get("ai_provider")
        if provider in {"none", "openai"}:
            return provider
        return "openai" if provider is None and key else "none"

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
