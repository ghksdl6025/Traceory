import argparse
import asyncio
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.process_improvement_flow import run_full_process_improvement_flow
from orchestration.trace_logger import to_jsonable


DEFAULT_QUESTION = "is the approval step taking too long?"


def _called_tools_from_evidence(evidence: dict) -> list[str]:
    tools: list[str] = []
    if "transition_candidates" in evidence:
        tools.append("find_transitions")
    if "average_waiting_times" in evidence:
        tools.append("get_average_waiting_times")
    if "case_durations" in evidence:
        tools.append("get_case_durations")
    if "documentation_evidence" in evidence:
        tools.append("retrieve_process_policy")
    return tools


def _next_step_value(next_step) -> str | None:
    if isinstance(next_step, dict):
        return next_step.get("value")
    return next_step


async def run_demo(question: str) -> dict:
    result = await run_full_process_improvement_flow(
        question=question,
        approval_decision=None,
        interactive_approval=False,
    )
    deterministic_state = result.get("deterministic_state", {})
    evidence = deterministic_state.get("collected_evidence", {})
    answer = result.get("agentic_answer", {})
    next_step = _next_step_value(answer.get("next_step"))

    return {
        "user_question": question,
        "status": result.get("status"),
        "mcp_tools_called": _called_tools_from_evidence(evidence),
        "evidence_collected": {
            "keys": sorted(evidence.keys()),
            "collection_notes": evidence.get("collection_notes", []),
            "tool_source": evidence.get("tool_source"),
            "mcp_server_url": evidence.get("mcp_server_url"),
        },
        "specialist_outputs": answer.get("specialist_outputs"),
        "supervisor_answer": answer,
        "next_step": next_step,
        "follow_up_route_needed": next_step not in {None, "answer_now"},
        "approval_required": result.get("approval_required"),
        "approval_request": result.get("approval_request"),
        "errors": [],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Live E2E Process Intelligence demo: MCP evidence collection plus supervisor reasoning."
    )
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        result = asyncio.run(run_demo(args.question))
    except Exception as exc:
        result = {
            "user_question": args.question,
            "status": "failed",
            "mcp_tools_called": [],
            "evidence_collected": {},
            "specialist_outputs": None,
            "supervisor_answer": None,
            "next_step": None,
            "follow_up_route_needed": False,
            "approval_required": None,
            "approval_request": None,
            "errors": [f"{type(exc).__name__}: {exc}"],
        }

    if args.json:
        print(json.dumps(to_jsonable(result), indent=2, ensure_ascii=False, default=str))
        return

    print("=== Real Multi-Agent MCP Flow Demo ===")
    print(f"Question: {result['user_question']}")
    print(f"Status: {result['status']}")
    print(f"MCP tools called: {', '.join(result['mcp_tools_called']) or 'none'}")
    print(f"Evidence collected: {json.dumps(result['evidence_collected'], indent=2, ensure_ascii=False)}")
    print(f"Next step: {result['next_step']}")
    print(f"Follow-up route needed: {result['follow_up_route_needed']}")
    print(f"Approval required: {result['approval_required']}")
    print("\nSpecialist outputs:")
    print(json.dumps(result["specialist_outputs"], indent=2, ensure_ascii=False, default=str))
    print("\nSupervisor answer:")
    print(json.dumps(result["supervisor_answer"], indent=2, ensure_ascii=False, default=str))
    if result["errors"]:
        print("\nErrors:")
        for error in result["errors"]:
            print(f"- {error}")


if __name__ == "__main__":
    main()
