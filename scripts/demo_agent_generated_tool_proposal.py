import argparse
import asyncio
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from agents import Runner

from pi_agents.multi_agent_agents import process_analysis_agent
from pi_schemas.multi_agent import (
    ProcessAnalysisResult,
)
from tool_registry.proposal_converter import convert_tool_proposal_draft_to_spec
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_store import ToolProposalStore

DEFAULT_STORE_PATH = Path("logs/agent_generated_tool_proposals.json")


def build_agent_tool_gap_prompt() -> str:
    """Build a controlled prompt that asks the Process Analyst Agent to identify a tool gap.

    The prompt provides available tools and asks for a structured ProcessAnalysisResult.
    The agent must not generate executable code.
    """

    registry = build_process_analysis_tool_registry()
    available_tools = [spec.model_dump(mode="json") for spec in registry.list_tools()]

    prompt_payload = {
        "user_question": (
            "Which cases have repeated shipment approval loops, and how often "
            "does this rework happen?"
        ),
        "available_process_analysis_tools": available_tools,
        "provided_process_evidence": {
            "event_log_available": True,
            "note": (
                "The event log is available, but the currently provided evidence only "
                "contains waiting-time and case-duration capabilities. No existing tool "
                "directly detects repeated activity loops or rework patterns."
            ),
        },
        "instruction": (
                "Analyze whether the available process-analysis tools are sufficient. "
                "If they are not sufficient, return status='needs_new_tool'. "
                "Fill tool_gap.is_tool_gap=true and include tool_gap.proposed_tool_draft. "
                "The proposed draft must describe a read-only process-analysis function. "
                "Do not output raw JSON schemas. Do not write executable Python code. "
                "Use input_parameters and output_fields instead of JSON schema dictionaries. "
                "Include at least one sample test case using input_values. "
                "The proposed tool must not execute business actions and must not modify source event logs."
                ),
    }

    return json.dumps(prompt_payload, indent=2)


async def generate_process_tool_proposal_from_agent() -> ProcessAnalysisResult:
    """Run the Process Analyst Agent and return its structured result."""

    prompt = build_agent_tool_gap_prompt()
    result = await Runner.run(process_analysis_agent, prompt)

    final_output = result.final_output

    if isinstance(final_output, ProcessAnalysisResult):
        return final_output

    return ProcessAnalysisResult.model_validate(final_output)

def store_agent_generated_tool_proposal(
    *,
    process_result: ProcessAnalysisResult,
    store_path: Path,
) -> dict[str, Any]:
    """Store a tool proposal from a ProcessAnalysisResult if one exists.

    This function validates and stores the proposal. It does not approve,
    execute, implement, or register the proposed tool.
    """

    if not process_result.tool_gap.is_tool_gap:
        return {
            "stored": False,
            "reason": "Process result did not report a tool gap.",
            "process_result": process_result.model_dump(mode="json"),
        }

    proposed_tool_draft = process_result.tool_gap.proposed_tool_draft

    if proposed_tool_draft is None:
        return {
            "stored": False,
            "reason": "Process result reported a tool gap but did not include a proposed_tool_draft.",
            "process_result": process_result.model_dump(mode="json"),
        }
    
    backend_proposal = convert_tool_proposal_draft_to_spec(proposed_tool_draft)

    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(store_path)

    stored_record = store.submit_proposal(
        proposal=backend_proposal,
        registry=registry,
    )

    return {
        "stored": True,
        "proposal_id": stored_record.proposal_id,
        "proposal_status": stored_record.proposal.status,
        "validation_report": stored_record.validation_report,
        "proposed_tool_name": stored_record.proposal.name,
        "process_result": process_result.model_dump(mode="json"),
        "safety_note": (
            "The agent-generated proposal was stored for review only. "
            "No code was executed, no handler was generated, and the tool was not "
            "registered in the active registry."
        ),
    }


async def run_demo(
    *,
    store_path: Path,
) -> dict[str, Any]:
    """Run the agent-generated tool proposal demo."""

    process_result = await generate_process_tool_proposal_from_agent()

    return store_agent_generated_tool_proposal(
        process_result=process_result,
        store_path=store_path,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Demo agent-generated process-analysis tool proposal storage."
    )
    parser.add_argument(
        "--store-path",
        type=Path,
        default=DEFAULT_STORE_PATH,
        help="Path to the file-backed proposal store.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the proposal store before running.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print result as JSON.",
    )

    args = parser.parse_args()

    if args.reset and args.store_path.exists():
        args.store_path.unlink()

    result = asyncio.run(run_demo(store_path=args.store_path))

    if args.json:
        print(json.dumps(result, indent=2))
        return

    print("Agent-generated tool proposal demo completed.")
    print(f"Stored: {result['stored']}")

    if result["stored"]:
        print(f"Proposal ID: {result['proposal_id']}")
        print(f"Proposal status: {result['proposal_status']}")
        print(f"Proposed tool name: {result['proposed_tool_name']}")
        print(f"Validation valid: {result['validation_report']['is_valid']}")
        print(result["safety_note"])
    else:
        print(f"Reason: {result['reason']}")


if __name__ == "__main__":
    main()
