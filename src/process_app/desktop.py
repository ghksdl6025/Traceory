from __future__ import annotations

import base64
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


def splash_html(logo_path: Path) -> str:
    logo = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      background: #f3f6fa;
      color: #10223e;
      font-family: "Segoe UI", sans-serif;
    }}
    main {{ text-align: center; }}
    img {{
      width: 112px;
      height: 112px;
      border-radius: 24px;
      box-shadow: 0 14px 36px rgba(11, 51, 112, 0.18);
    }}
    h1 {{ margin: 20px 0 7px; font-size: 25px; }}
    p {{ margin: 0; color: #637087; font-size: 13px; }}
    .loader {{
      width: 124px;
      height: 3px;
      margin: 22px auto 0;
      overflow: hidden;
      border-radius: 4px;
      background: #dce5f0;
    }}
    .loader::after {{
      content: "";
      display: block;
      width: 45%;
      height: 100%;
      border-radius: inherit;
      background: #0877d1;
      animation: loading 1.2s ease-in-out infinite;
    }}
    @keyframes loading {{
      from {{ transform: translateX(-110%); }}
      to {{ transform: translateX(230%); }}
    }}
  </style>
</head>
<body>
  <main>
    <img src="data:image/png;base64,{logo}" alt="">
    <h1>Traceory</h1>
    <p>Preparing your process workspace...</p>
    <div class="loader" aria-label="Loading"></div>
  </main>
</body>
</html>"""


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

    import webview

    root = bundle_root()
    window = webview.create_window(
        APP_NAME,
        html=splash_html(root / "resources" / "traceory-icon.png"),
        width=1440,
        height=920,
        min_size=(1100, 700),
    )
    servers: list[tuple[Any, threading.Thread]] = []
    startup_errors: list[Exception] = []

    def initialize() -> None:
        try:
            mcp_port = find_free_port()
            api_port = find_free_port()
            os.environ["PROCESS_MCP_SERVER_URL"] = (
                f"http://127.0.0.1:{mcp_port}/mcp"
            )

            from fastapi.staticfiles import StaticFiles

            from mcp_server.process_mining_server import mcp
            from process_app.main import create_app

            frontend_dir = root / "frontend" / "dist"
            if not frontend_dir.is_dir():
                raise FileNotFoundError(
                    f"Bundled frontend was not found: {frontend_dir}"
                )

            api_app = create_app()
            api_app.mount(
                "/",
                StaticFiles(directory=frontend_dir, html=True),
                name="frontend",
            )
            servers.extend(
                (
                    start_server(mcp.streamable_http_app(), mcp_port),
                    start_server(api_app, api_port),
                )
            )
            window.load_url(f"http://127.0.0.1:{api_port}")
        except Exception as error:
            startup_errors.append(error)
            window.destroy()

    try:
        webview.start(initialize)
    finally:
        for server, thread in servers:
            server.should_exit = True
            thread.join(5)
    if startup_errors:
        raise startup_errors[0]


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
