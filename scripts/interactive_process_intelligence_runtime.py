import argparse
import asyncio
import json
from pathlib import Path
import sys
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from orchestration.process_intelligence_runtime import (
    ApprovalDecisionPrompt,
    CustomFunctionGenerationDecisionPrompt,
    RuntimeDecision,
    run_process_intelligence_runtime,
)
from orchestration.runtime_event_log import RuntimeEventLogger
from orchestration.trace_logger import to_jsonable


DEFAULT_PROPOSAL_STORE = Path("logs/process_intelligence_tool_proposals.json")
DEFAULT_TRACE_DIR = Path("logs/runtime_traces")


async def run_interactive(
    input_func: Callable[[str], str] = input,
    print_func: Callable[[str], None] = print,
):
    question = _ask_required(input_func, "Question: ")
    use_openai_web = _ask_yes_no(input_func, "Use OpenAI web evidence when needed? [y/N]: ")
    allow_custom_generation = _ask_yes_no(
        input_func,
        "Allow read-only custom function generation if needed? [y/N]: ",
    )
    trace_dir = DEFAULT_TRACE_DIR

    provider = None
    if use_openai_web:
        from web_evidence.openai_provider import OpenAIWebEvidenceProvider

        provider = OpenAIWebEvidenceProvider()

    logger = RuntimeEventLogger()
    logger.completed("Interactive user question received", user_input=question)

    result = await run_process_intelligence_runtime(
        user_input=question,
        proposal_store_path=DEFAULT_PROPOSAL_STORE,
        web_evidence_provider=provider,
        runtime_logger=logger,
        export_trace_dir=trace_dir,
        allow_custom_function_generation=allow_custom_generation,
        approval_decision_provider=_approval_provider(input_func, print_func, logger),
        custom_function_generation_decision_provider=_custom_provider(input_func, print_func, logger),
        auto_register_readonly_custom_function=True,
        execute_registered_custom_function_once=True,
    )

    _print_result(result.model_dump(mode="json"), print_func)
    return result


def _approval_provider(input_func, print_func, logger: RuntimeEventLogger):
    def decide(prompt: ApprovalDecisionPrompt) -> RuntimeDecision:
        action = prompt.proposed_action or {}
        risk = prompt.risk_assessment or {}
        print_func("\nApproval required:")
        print_func(f"Approval ID: {prompt.approval_id}")
        print_func(f"Proposed action: {action.get('action_description')}")
        print_func(f"Action type: {action.get('action_type')}")
        print_func(f"Target: {action.get('target_object')}")
        print_func(f"Why approval is needed: {action.get('reason') or risk.get('reason')}")
        print_func(f"Risk level: {risk.get('risk_level')}")
        print_func(
            "If approved, the runtime will only simulate this action and record "
            "the simulated result. No real email, ERP update, database write, "
            "or RPA action will be executed."
        )
        decision = _ask_decision(input_func, "Approve simulation-only action? [approve/reject/skip]: ")
        logger.completed(
            "Interactive approval decision received",
            approval_id=prompt.approval_id,
            output_summary=f"decision={decision}",
        )
        return decision

    return decide


def _custom_provider(input_func, print_func, logger: RuntimeEventLogger):
    def decide(prompt: CustomFunctionGenerationDecisionPrompt) -> RuntimeDecision:
        print_func("\nRead-only custom analysis function proposal:")
        print_func(f"Proposal ID: {prompt.proposal_id}")
        print_func(f"Proposed tool: {prompt.proposed_tool_name}")
        print_func(f"Purpose: {prompt.purpose}")
        print_func("Safety limits:")
        for item in prompt.safety_limits:
            print_func(f"- {item}")
        decision = _ask_decision(
            input_func,
            "Generate, validate, register, and execute this read-only custom analysis function once? [approve/reject/skip]: ",
        )
        logger.completed(
            "Interactive custom function generation decision received",
            proposal_id=prompt.proposal_id,
            output_summary=f"decision={decision}",
        )
        return decision

    return decide


def _ask_required(input_func, prompt: str) -> str:
    while True:
        value = input_func(prompt).strip()
        if value:
            return value


def _ask_yes_no(input_func, prompt: str) -> bool:
    return input_func(prompt).strip().lower() in {"y", "yes"}


def _ask_decision(input_func, prompt: str) -> RuntimeDecision:
    value = input_func(prompt).strip().lower()
    return value if value in {"approve", "reject", "skip"} else "skip"


def _print_result(payload: dict, print_func) -> None:
    followup = payload.get("followup_result") or {}
    metadata = followup.get("metadata") or {}
    custom_execution = payload.get("custom_execution_result") or {}
    custom_artifact = payload.get("custom_function_artifact") or {}
    action_execution = payload.get("action_execution_result") or {}

    print_func("\nFinal answer:")
    print_func(payload["final_answer"]["summary"])
    print_func(f"\nRuntime status: {payload['runtime_status']}")
    print_func(f"Next step: {payload['final_answer'].get('next_step')}")
    print_func(f"Approval status: {_approval_status(payload)}")
    print_func(f"Simulation executed: {payload.get('simulation_executed')}")
    print_func(f"Business action executed: {payload.get('business_action_executed')}")
    if action_execution:
        print_func("\nSimulation result:")
        print_func(f"Simulated action: {action_execution.get('action_type')}")
        print_func(f"Target: {action_execution.get('target_object')}")
        print_func(f"Status: {action_execution.get('status')}")
        print_func(f"Result: {action_execution.get('message')}")
        print_func(f"Real execution performed: {action_execution.get('real_execution_performed')}")
    print_func(f"Custom function generated: {bool(custom_artifact)}")
    print_func(f"Custom function registered: {bool(custom_artifact.get('registration_record_path'))}")
    print_func(f"Custom function executed once: {custom_execution.get('executed_once')}")
    print_func(f"Web evidence items: {_web_item_count(metadata)}")


def _approval_status(payload: dict) -> str | None:
    approval = payload.get("approval_request")
    return approval.get("status") if approval else None


def _web_item_count(metadata: dict) -> int:
    web_result = metadata.get("web_evidence_result") or {}
    items = web_result.get("items", []) if isinstance(web_result, dict) else []
    return len(items)


def main() -> None:
    argparse.ArgumentParser(
        description="Interactive Process Intelligence runtime CLI."
    ).parse_args()
    asyncio.run(run_interactive())


if __name__ == "__main__":
    main()
