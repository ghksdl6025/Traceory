from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


DEFAULT_SCENARIO_PATH = Path(__file__).with_name("runtime_golden_scenarios.json")


def load_scenarios(path: Path = DEFAULT_SCENARIO_PATH) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def should_skip_scenario(
    scenario: dict[str, Any],
    *,
    include_openai_web: bool,
    include_live_llm: bool = False,
) -> bool:
    return (
        bool(scenario.get("requires_openai_web")) and not include_openai_web
    ) or (
        bool(scenario.get("requires_live_llm")) and not include_live_llm
    )


def check_runtime_invariants(
    payload: dict[str, Any],
    expected: dict[str, Any],
    *,
    base_dir: Path | None = None,
) -> list[str]:
    failures: list[str] = []

    for path, expected_value in expected.get("equals", {}).items():
        actual = _get(payload, path)
        if actual != expected_value:
            failures.append(f"{path}: expected {expected_value!r}, got {actual!r}")

    for path in expected.get("exists", []):
        if _get(payload, path, missing=None) is None:
            failures.append(f"{path}: missing")

    for path in expected.get("true_fields", []):
        if _get(payload, path) is not True:
            failures.append(f"{path}: expected true")

    for path in expected.get("false_fields", []):
        if _get(payload, path) is not False:
            failures.append(f"{path}: expected false")

    for path in expected.get("none_fields", []):
        if _get(payload, path, missing=None) is not None:
            failures.append(f"{path}: expected null/missing")

    for path, minimum in expected.get("min_lengths", {}).items():
        value = _get(payload, path, missing=[])
        if not hasattr(value, "__len__") or len(value) < minimum:
            failures.append(f"{path}: expected length >= {minimum}, got {len(value) if hasattr(value, '__len__') else 'n/a'}")

    for path in expected.get("file_exists", []):
        file_value = _get(payload, path)
        file_path = _resolve_path(file_value, base_dir)
        if not file_path or not file_path.exists():
            failures.append(f"{path}: file not found: {file_value!r}")

    activities = [event.get("activity") for event in payload.get("runtime_events", []) if isinstance(event, dict)]
    for activity in expected.get("activity_exists", []):
        if activity not in activities:
            failures.append(f"runtime_events: missing activity {activity!r}")

    if expected.get("no_web_evidence_as_event_log"):
        for event in payload.get("runtime_events", []):
            if (
                isinstance(event, dict)
                and event.get("evidence_type") == "event_log"
                and "web" in str(event.get("activity", "")).lower()
            ):
                failures.append("external_web evidence was logged as event_log evidence")
                break

    if expected.get("custom_function_safe_outcome"):
        failures.extend(_check_custom_function_safe_outcome(payload))

    return failures


def write_eval_outputs(rows: list[dict[str, Any]], output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "eval_summary.json"
    csv_path = output_dir / "eval_summary.csv"
    json_path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

    fieldnames = ["name", "status", "skipped", "passed", "failure_count", "result_path"]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})

    return {"json": str(json_path), "csv": str(csv_path)}


def _get(data: Any, path: str, *, missing: Any = "__missing__") -> Any:
    current = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return missing
    return current


def _resolve_path(value: Any, base_dir: Path | None) -> Path | None:
    if not value:
        return None
    path = Path(str(value))
    if path.is_absolute() or base_dir is None:
        return path
    return base_dir / path


def _check_custom_function_safe_outcome(payload: dict[str, Any]) -> list[str]:
    failures = []
    execution = payload.get("custom_execution_result")
    artifact = payload.get("custom_function_artifact")
    if not artifact:
        failures.append("custom_function_artifact: missing")
        return failures

    if execution is None:
        return failures

    if execution.get("executed_once") is not True:
        failures.append("custom_execution_result.executed_once: expected true")
    if execution.get("evidence_type") != "event_log":
        failures.append("custom_execution_result.evidence_type: expected event_log")
    if execution.get("registered_readonly") is not True:
        failures.append("custom_execution_result.registered_readonly: expected true")
    return failures
