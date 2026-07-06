import argparse
import asyncio
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from orchestration.process_intelligence_runtime import run_process_intelligence_runtime
from orchestration.runtime_event_log import RuntimeEventLogger
from orchestration.trace_logger import to_jsonable


DEFAULT_QUESTION = "is the approval step taking too long?"
DEFAULT_PROPOSAL_STORE = Path("logs/process_intelligence_tool_proposals.json")
SCENARIO_QUESTIONS = {
    "process_only": DEFAULT_QUESTION,
    "web_followup": (
        "Given our internal shipment SLA, what are common external causes of "
        "shipment delays in logistics or warehouse fulfillment?"
    ),
    "action_approval": (
        "Based on the shipment delay evidence, recommend a safe remediation action "
        "and request approval before applying it."
    ),
    "tool_gap": "Which cases contain rework loops and how often do repeated activities happen before shipment?",
}


def _mcp_evidence_was_collected(result: dict) -> bool:
    evidence = result.get("deterministic_state", {}).get("collected_evidence", {})
    return evidence.get("tool_source") == "mcp"


async def run_demo(
    question: str,
    use_openai_web: bool,
    scenario: str,
    export_trace_dir: Path,
    force_web_followup: bool,
    allow_custom_function_generation: bool,
    custom_function_generation_decision: str | None,
    approval_decision: str | None,
    auto_register_readonly_custom_function: bool,
    execute_custom_function_once: bool,
):
    provider = None
    if use_openai_web:
        from web_evidence.openai_provider import OpenAIWebEvidenceProvider

        provider = OpenAIWebEvidenceProvider()

    logger = RuntimeEventLogger()

    return await run_process_intelligence_runtime(
        user_input=question,
        proposal_store_path=DEFAULT_PROPOSAL_STORE,
        web_evidence_provider=provider,
        runtime_logger=logger,
        export_trace_dir=export_trace_dir,
        force_web_followup=force_web_followup,
        allow_custom_function_generation=allow_custom_function_generation,
        custom_function_generation_decision=custom_function_generation_decision,
        approval_decision=approval_decision,
        auto_register_readonly_custom_function=auto_register_readonly_custom_function,
        execute_registered_custom_function_once=execute_custom_function_once,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified Process Intelligence runtime demo.")
    parser.add_argument(
        "--scenario",
        choices=["process_only", "web_followup", "action_approval", "tool_gap"],
        default="process_only",
    )
    parser.add_argument("--question")
    parser.add_argument("--use-openai-web", action="store_true")
    parser.add_argument("--force-web-followup", action="store_true")
    parser.add_argument("--allow-custom-function-generation", action="store_true")
    parser.add_argument(
        "--custom-function-generation-decision",
        choices=["approve", "reject", "skip"],
    )
    parser.add_argument("--approval-decision", choices=["approve", "reject", "skip"])
    parser.add_argument("--interactive-approval", action="store_true")
    parser.add_argument("--no-auto-register-readonly-custom-function", action="store_true")
    parser.add_argument("--no-execute-custom-function-once", action="store_true")
    parser.add_argument("--export-trace-dir", type=Path, default=Path("logs/runtime_traces"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    question = args.question or SCENARIO_QUESTIONS[args.scenario]

    result = asyncio.run(
        run_demo(
            question,
            args.use_openai_web,
            args.scenario,
            args.export_trace_dir,
            args.force_web_followup,
            args.allow_custom_function_generation,
            args.custom_function_generation_decision,
            _approval_decision(args.approval_decision, args.interactive_approval),
            not args.no_auto_register_readonly_custom_function,
            not args.no_execute_custom_function_once,
        )
    )
    payload = result.model_dump(mode="json")

    if args.json:
        print(json.dumps(to_jsonable(payload), indent=2, ensure_ascii=False, default=str))
        return

    print("=== Process Intelligence Runtime Demo ===")
    print(f"Trace ID: {result.trace_id}")
    print(f"Runtime status: {result.runtime_status}")
    print(f"Web follow-up mode: {'forced' if args.force_web_followup else 'natural'}")
    print(f"Initial answer status: {result.initial_answer.status}")
    print(f"Initial next_step: {result.initial_answer.next_step}")
    if result.followup_result:
        print(f"Follow-up route: {result.followup_result.route}")
        print(f"Follow-up status: {result.followup_result.status}")
    else:
        print("Follow-up route: none")
        print("Follow-up status: none")
    print(f"Final answer status: {result.final_answer.status}")
    print(f"Final answer summary: {result.final_answer.summary}")
    print(f"Final next_step: {result.final_answer.next_step}")
    print(f"MCP evidence collected: {_mcp_evidence_was_collected(payload['initial_flow_result'])}")
    print(f"Web evidence items: {_web_item_count(payload.get('followup_result'))}")
    print(f"Approval required: {payload['initial_flow_result'].get('approval_required')}")
    print(f"Runtime approval required: {payload.get('approval_required')}")
    print(f"Approval ID: {_approval_field(payload, 'approval_id')}")
    print(f"Approval decision: {payload.get('approval_decision')}")
    print(f"Simulation executed: {payload.get('simulation_executed')}")
    print(f"Action execution status: {_action_execution_field(payload, 'status')}")
    print(f"Simulation only: {_action_execution_field(payload, 'simulation_only')}")
    print(f"Business action executed: {payload.get('business_action_executed')}")
    print(f"Proposal ID: {_proposal_id(payload.get('followup_result'))}")
    print(f"Proposed tool: {_proposal_field(payload.get('followup_result'), 'proposed_tool_name')}")
    print(f"Proposal status: {_proposal_field(payload.get('followup_result'), 'proposal_status')}")
    print(f"Proposal store: {_proposal_field(payload.get('followup_result'), 'proposal_store_path')}")
    print(f"Executable code generated: {_proposal_field(payload.get('followup_result'), 'executable_code_generated')}")
    print(f"Tool registered: {_proposal_field(payload.get('followup_result'), 'tool_registered')}")
    print(f"Generation decision: {args.custom_function_generation_decision or 'skip'}")
    print(f"Custom artifact path: {_custom_artifact_field(payload, 'artifact_dir')}")
    print(f"Static validation status: {_custom_artifact_field(payload, 'validation_report_path')}")
    print(f"Sandbox status: {_custom_artifact_field(payload, 'sandbox_result_path')}")
    print(f"Registered readonly: {_custom_registered(payload)}")
    print(f"Executed once: {_custom_execution_field(payload, 'executed_once')}")
    print(f"Custom execution status: {_custom_execution_field(payload, 'status')}")
    print(f"Production executed: {_custom_execution_field(payload, 'production_executed')}")
    print(f"Business action executed: {_custom_execution_field(payload, 'business_action_executed')}")
    print("Exported files:")
    for name, path in result.exported_files.items():
        print(f"- {name}: {path}")
    if result.notes:
        print("Notes:")
        for note in result.notes:
            print(f"- {note}")

def _web_item_count(followup_result: dict | None) -> int:
    if not followup_result:
        return 0
    web_result = followup_result.get("metadata", {}).get("web_evidence_result", {})
    return len(web_result.get("items", [])) if isinstance(web_result, dict) else 0


def _proposal_id(followup_result: dict | None) -> str | None:
    if not followup_result:
        return None
    return followup_result.get("metadata", {}).get("proposal_id")


def _proposal_field(followup_result: dict | None, field: str):
    if not followup_result:
        return None
    return followup_result.get("metadata", {}).get(field)


def _custom_artifact_field(payload: dict, field: str):
    artifact = payload.get("custom_function_artifact")
    return artifact.get(field) if artifact else None


def _custom_execution_field(payload: dict, field: str):
    execution = payload.get("custom_execution_result")
    return execution.get(field) if execution else None


def _custom_registered(payload: dict):
    artifact = payload.get("custom_function_artifact")
    return bool(artifact and artifact.get("registration_record_path"))


def _approval_decision(decision: str | None, interactive: bool) -> str | None:
    if not interactive:
        return decision
    value = input("Approve simulated action? [approve/reject/skip]: ").strip().lower()
    return value if value in {"approve", "reject", "skip"} else "skip"


def _approval_field(payload: dict, field: str):
    approval = payload.get("approval_request")
    return approval.get(field) if approval else None


def _action_execution_field(payload: dict, field: str):
    execution = payload.get("action_execution_result")
    return execution.get(field) if execution else None


if __name__ == "__main__":
    main()
