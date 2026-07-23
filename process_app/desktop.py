from __future__ import annotations

import multiprocessing
import os
import socket
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

APP_NAME = "Agentic Process Analyst"
APP_DATA_DIR_NAME = "AgenticProcessAnalyst"


def bundle_root() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))


def user_data_dir() -> Path:
    local_app_data = os.getenv("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / APP_DATA_DIR_NAME


def find_free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_port(port: int, timeout_seconds: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with socket.socket() as connection:
            connection.settimeout(0.2)
            if connection.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    raise RuntimeError(f"Local service did not start on port {port}.")


def start_server(app: Any, port: int):
    import uvicorn

    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            access_log=False,
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for_port(port)
    return server, thread


def main() -> None:
    data_dir = user_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    os.chdir(data_dir)

    mcp_port = find_free_port()
    api_port = find_free_port()
    os.environ["PROCESS_MCP_SERVER_URL"] = f"http://127.0.0.1:{mcp_port}/mcp"

    from fastapi.staticfiles import StaticFiles
    import webview

    from mcp_server.process_mining_server import mcp
    from process_app.main import create_app

    frontend_dir = bundle_root() / "frontend" / "dist"
    if not frontend_dir.is_dir():
        raise FileNotFoundError(f"Bundled frontend was not found: {frontend_dir}")

    api_app = create_app()
    api_app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

    mcp_server, mcp_thread = start_server(mcp.streamable_http_app(), mcp_port)
    api_server, api_thread = start_server(api_app, api_port)
    try:
        webview.create_window(
            APP_NAME,
            f"http://127.0.0.1:{api_port}",
            width=1440,
            height=920,
            min_size=(1100, 700),
        )
        webview.start()
    finally:
        api_server.should_exit = True
        mcp_server.should_exit = True
        api_thread.join(5)
        mcp_thread.join(5)


def show_startup_error(error: Exception) -> None:
    try:
        data_dir = user_data_dir()
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "startup-error.log").write_text(
            "".join(traceback.format_exception(error)),
            encoding="utf-8",
        )
    except Exception:
        pass

    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None,
            str(error),
            f"{APP_NAME} could not start",
            0x10,
        )
    except Exception:
        pass


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        main()
    except Exception as exc:
        show_startup_error(exc)
        raise
