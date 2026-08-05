"""Measure first and repeated event-log import through the first finding."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import pandas as pd
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from process_app.config import settings
from process_app.main import create_app


MAPPING = {
    "case_id_column": "Case ID",
    "activity_column": "Activity",
    "timestamp_column": "Complete Timestamp",
    "resource_column": "Resource",
}


def timed(call):
    started = perf_counter()
    response = call()
    response.raise_for_status()
    return response.json(), round((perf_counter() - started) * 1000, 1)


def measure(client: TestClient, path: Path) -> dict[str, object]:
    content = path.read_bytes()
    first, upload_ms = timed(
        lambda: client.post("/api/logs/upload", files={"file": (path.name, content)})
    )
    _, mapping_ms = timed(
        lambda: client.post(f"/api/logs/{first['log_id']}/column-mapping", json=MAPPING)
    )
    story, story_ms = timed(
        lambda: client.get(f"/api/logs/{first['log_id']}/process-story")
    )
    repeated, repeat_upload_ms = timed(
        lambda: client.post("/api/logs/upload", files={"file": (path.name, content)})
    )
    repeated_story, repeat_story_ms = timed(
        lambda: client.get(f"/api/logs/{repeated['log_id']}/process-story")
    )
    return {
        "rows": first["row_count"],
        "first_ms": {
            "upload": upload_ms,
            "confirm_mapping": mapping_ms,
            "first_finding": story_ms,
            "total": round(upload_ms + mapping_ms + story_ms, 1),
        },
        "repeat_ms": {
            "upload": repeat_upload_ms,
            "first_finding": repeat_story_ms,
            "total": round(repeat_upload_ms + repeat_story_ms, 1),
        },
        "saved_mapping_reused": repeated["log_id"] == first["log_id"],
        "finding_count": len(story["findings"]),
        "repeat_finding_count": len(repeated_story["findings"]),
    }


def main() -> None:
    csv_path = Path("data/sample_log3.csv")
    with TemporaryDirectory(prefix="traceory-v065-import-") as temp_dir:
        temp_path = Path(temp_dir)
        xlsx_path = temp_path / "sample_log3.xlsx"
        pd.read_csv(csv_path).to_excel(xlsx_path, index=False)
        settings.data_dir = temp_path / "app-data"
        settings.uploads_dir = settings.data_dir / "uploads"
        client = TestClient(create_app())
        print(json.dumps({
            "dataset": str(csv_path),
            "xlsx_note": "Same event log exported to XLSX for format comparison.",
            "csv": measure(client, csv_path),
            "xlsx": measure(client, xlsx_path),
        }, indent=2))


if __name__ == "__main__":
    main()
