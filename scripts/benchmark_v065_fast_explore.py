"""Measure the current 0.6.5 Fast Explore path on the five-file demo."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app
import process_app.services.journey_service as journey_module


DEMO_FILES = [
    "05_customer_service.xlsx",
    "01_orders.xlsx",
    "02_payments.xlsx",
    "03_warehouse.xlsx",
    "04_shipments.xlsx",
]


def request(client: TestClient, method: str, path: str, **kwargs):
    started = perf_counter()
    response = getattr(client, method)(path, **kwargs)
    response.raise_for_status()
    return response.json(), round((perf_counter() - started) * 1000, 1)


def main() -> None:
    source_dir = Path("data/multi_file_demo")
    if not source_dir.exists():
        raise SystemExit(f"Demo data not found: {source_dir}")

    counts = {"journey_source_reads": 0, "relationship_suggestion_passes": 0, "case_id_propagation_passes": 0}
    original_read = journey_module.LogService.read_frame
    original_suggest = journey_module.JourneyService.suggest_relationships
    original_propagate = journey_module._propagate_case_ids

    def counted_read(*args, **kwargs):
        counts["journey_source_reads"] += 1
        return original_read(*args, **kwargs)

    def counted_propagate(*args, **kwargs):
        counts["case_id_propagation_passes"] += 1
        return original_propagate(*args, **kwargs)

    journey_module.LogService.read_frame = counted_read
    journey_module._propagate_case_ids = counted_propagate
    try:
        with TemporaryDirectory(prefix="traceory-v065-") as temp_dir:
            settings.data_dir = Path(temp_dir)
            settings.uploads_dir = settings.data_dir / "uploads"
            client = TestClient(create_app())
            log_ids = []
            source_rows = 0
            upload_ms = 0.0
            for filename in DEMO_FILES:
                payload, elapsed = request(
                    client,
                    "post",
                    "/api/logs/upload",
                    files={"file": (filename, (source_dir / filename).read_bytes())},
                )
                log_ids.append(payload["log_id"])
                source_rows += payload["row_count"] or 0
                upload_ms += elapsed

            journey, create_ms = request(client, "post", "/api/journeys", json={"log_ids": log_ids})
            def counted_suggest(service, journey_id):
                record = service.get(journey_id)
                if record and not record.relationship_suggestion_cache:
                    counts["relationship_suggestion_passes"] += 1
                return original_suggest(service, journey_id)

            journey_module.JourneyService.suggest_relationships = counted_suggest
            draft, draft_ms = request(client, "get", f"/api/journeys/{journey['journey_id']}/process-draft")
            candidate = next(item for item in draft["candidates"] if item["status"] == "ready")
            draft_counts = counts.copy()
            built, build_ms = request(
                client,
                "post",
                f"/api/journeys/{journey['journey_id']}/build",
                json={
                    "source_log_ids": candidate["source_log_ids"],
                    "suggestion_ids": [item["suggestion_id"] for item in candidate["relationships"]],
                    "steps": candidate["stages"],
                },
            )
            log_id = built["generated_log_id"]
            selected_build_count_increase = {
                key: counts[key] - draft_counts[key] for key in counts
            }
            generated_log, fetch_ms = request(client, "get", f"/api/logs/{log_id}")
            _, preview_ms = request(client, "get", f"/api/logs/{log_id}/preview")
            _, profile_ms = request(client, "get", f"/api/logs/{log_id}/profile")
            _, story_ms = request(client, "get", f"/api/journeys/{journey['journey_id']}/process-story")
            _, map_ms = request(client, "get", f"/api/logs/{log_id}/process-map")
            cold_counts = counts.copy()
            _, warm_build_ms = request(client, "post", f"/api/journeys/{journey['journey_id']}/build")
            _, warm_profile_ms = request(client, "get", f"/api/logs/{log_id}/profile")
            _, warm_story_ms = request(client, "get", f"/api/journeys/{journey['journey_id']}/process-story")

            print(json.dumps({
                "dataset": {"files": len(DEMO_FILES), "source_rows": source_rows},
                "generated": {
                    "events": generated_log["row_count"],
                    "log_id": log_id,
                    "context_summary": generated_log["process_context"]["summary"],
                },
                "cold_ms": {"upload": upload_ms, "create": create_ms, "process_draft": draft_ms, "selected_build": build_ms, "generated_log_fetch": fetch_ms, "preview": preview_ms, "profile": profile_ms, "process_story": story_ms, "process_map": map_ms},
                "warm_ms": {"build": warm_build_ms, "profile": warm_profile_ms, "process_story": warm_story_ms},
                "cold_counts": cold_counts,
                "selected_build_count_increase": selected_build_count_increase,
                "warm_count_increase": {
                    key: counts[key] - cold_counts[key] for key in counts
                },
                "journey_id": journey["journey_id"],
                "anchor_log_id": built["anchor_log_id"],
            }, indent=2))
    finally:
        journey_module.LogService.read_frame = original_read
        journey_module.JourneyService.suggest_relationships = original_suggest
        journey_module._propagate_case_ids = original_propagate


if __name__ == "__main__":
    main()
