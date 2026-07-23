from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path
import sys
from typing import Any, Awaitable, Callable

SOURCE_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = SOURCE_ROOT.parent
sys.path.insert(0, str(SOURCE_ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from evals.runtime_invariants import (  # noqa: E402
    check_runtime_invariants,
    load_scenarios,
    should_skip_scenario,
    write_eval_outputs,
)
from orchestration.process_intelligence_runtime import run_process_intelligence_runtime  # noqa: E402
from orchestration.trace_logger import to_jsonable  # noqa: E402


RuntimeFunc = Callable[..., Awaitable[Any]]
DEFAULT_PROPOSAL_STORE_NAME = "process_intelligence_tool_proposals.json"


async def run_golden_eval(
    *,
    scenarios: list[dict[str, Any]],
    export_dir: Path,
    include_openai_web: bool = False,
    include_live_llm: bool = False,
    scenario_name: str | None = None,
    runtime_func: RuntimeFunc = run_process_intelligence_runtime,
) -> list[dict[str, Any]]:
    run_dir = export_dir / datetime.now().strftime("%Y%m%d_%H%M%S")
    rows: list[dict[str, Any]] = []

    for scenario in scenarios:
        name = scenario["name"]
        if scenario_name and name != scenario_name:
            continue

        scenario_dir = run_dir / name
        scenario_dir.mkdir(parents=True, exist_ok=True)
        result_path = scenario_dir / "result.json"

        if should_skip_scenario(
            scenario,
            include_openai_web=include_openai_web,
            include_live_llm=include_live_llm,
        ):
            row = _row(name, "skipped", True, True, [], result_path)
            rows.append(row)
            result_path.write_text(
                json.dumps({"skipped": True, "reason": _skip_reason(scenario)}, indent=2),
                encoding="utf-8",
            )
            continue

        try:
            result = await runtime_func(
                user_input=scenario["question"],
                proposal_store_path=scenario_dir / DEFAULT_PROPOSAL_STORE_NAME,
                web_evidence_provider=_web_provider(include_openai_web),
                export_trace_dir=scenario_dir,
                custom_function_artifact_root=scenario_dir / "custom_functions",
                approval_log_path=scenario_dir / "action_approvals.jsonl",
                action_execution_log_path=scenario_dir / "simulated_action_executions.jsonl",
                **scenario.get("runtime_options", {}),
            )
            payload = _to_payload(result)
            failures = check_runtime_invariants(
                payload,
                scenario.get("expected", {}),
                base_dir=PROJECT_ROOT,
            )
            result_path.write_text(
                json.dumps(to_jsonable(payload), indent=2, ensure_ascii=False, default=str),
                encoding="utf-8",
            )
            rows.append(_row(name, "passed" if not failures else "failed", False, not failures, failures, result_path))
        except Exception as exc:
            payload = {
                "error": f"{type(exc).__name__}: {exc}",
                "hint": "Start MCP server with: .venv\\Scripts\\python.exe -m mcp_server.process_mining_server",
            }
            result_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            rows.append(_row(name, "failed", False, False, [payload["error"], payload["hint"]], result_path))

    write_eval_outputs(rows, run_dir)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Process Intelligence golden runtime scenarios.")
    parser.add_argument("--scenario")
    parser.add_argument("--include-openai-web", action="store_true")
    parser.add_argument("--include-live-llm", action="store_true")
    parser.add_argument("--skip-openai-web", action="store_true", default=True)
    parser.add_argument("--export-dir", type=Path, default=Path("logs/evals"))
    parser.add_argument(
        "--scenario-file",
        type=Path,
        default=SOURCE_ROOT / "evals" / "runtime_golden_scenarios.json",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    rows = asyncio.run(
        run_golden_eval(
            scenarios=load_scenarios(args.scenario_file),
            export_dir=args.export_dir,
            include_openai_web=args.include_openai_web,
            include_live_llm=args.include_live_llm,
            scenario_name=args.scenario,
        )
    )

    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return

    _print_table(rows)


def _web_provider(include_openai_web: bool):
    if not include_openai_web:
        return None
    from web_evidence.openai_provider import OpenAIWebEvidenceProvider

    return OpenAIWebEvidenceProvider()


def _skip_reason(scenario: dict[str, Any]) -> str:
    if scenario.get("requires_openai_web"):
        return "requires OpenAI web"
    if scenario.get("requires_live_llm"):
        return "requires live LLM"
    return "skipped"


def _to_payload(result: Any) -> dict[str, Any]:
    if hasattr(result, "model_dump"):
        return result.model_dump(mode="json")
    if isinstance(result, dict):
        return result
    raise TypeError(f"Unsupported runtime result type: {type(result).__name__}")


def _row(
    name: str,
    status: str,
    skipped: bool,
    passed: bool,
    failures: list[str],
    result_path: Path,
) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "skipped": skipped,
        "passed": passed,
        "failures": failures,
        "failure_count": len(failures),
        "result_path": str(result_path),
    }


def _print_table(rows: list[dict[str, Any]]) -> None:
    print("Scenario | Status | Failures")
    print("--- | --- | ---")
    for row in rows:
        failures = "; ".join(row["failures"]) if row["failures"] else ""
        print(f"{row['name']} | {row['status']} | {failures}")


if __name__ == "__main__":
    main()
