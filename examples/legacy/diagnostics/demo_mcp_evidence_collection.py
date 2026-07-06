import argparse
import asyncio
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.evidence_collector import collect_evidence, format_collected_evidence_for_agent
from orchestration.evidence_policy import infer_required_evidence
from orchestration.tool_planner import create_tool_plan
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


async def run_demo(question: str) -> dict:
    policy = infer_required_evidence(question)
    tool_plan = create_tool_plan(question, policy)
    evidence = await collect_evidence(
        user_input=question,
        policy=policy,
        tool_plan=tool_plan,
    )

    return {
        "user_question": question,
        "mcp_server_url": evidence.get("mcp_server_url"),
        "mcp_tools_called": _called_tools_from_evidence(evidence),
        "evidence_keys": sorted(evidence.keys()),
        "collection_notes": evidence.get("collection_notes", []),
        "process_evidence_summary": format_collected_evidence_for_agent(evidence),
        "raw_evidence": to_jsonable(evidence),
        "errors": [],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Live MCP process-evidence collection demo. Requires the MCP server to be running."
    )
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        result = asyncio.run(run_demo(args.question))
    except Exception as exc:
        result = {
            "user_question": args.question,
            "mcp_tools_called": [],
            "evidence_keys": [],
            "collection_notes": [],
            "process_evidence_summary": "",
            "raw_evidence": {},
            "errors": [f"{type(exc).__name__}: {exc}"],
        }

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        return

    print("=== MCP Evidence Collection Demo ===")
    print(f"Question: {result['user_question']}")
    print(f"MCP server: {result.get('mcp_server_url')}")
    print(f"MCP tools called: {', '.join(result['mcp_tools_called']) or 'none'}")
    print(f"Evidence keys: {', '.join(result['evidence_keys']) or 'none'}")
    print("\nCollection notes:")
    for note in result["collection_notes"]:
        print(f"- {note}")
    print("\nProcess evidence summary:")
    print(result["process_evidence_summary"] or "No process evidence summary.")
    if result["errors"]:
        print("\nErrors:")
        for error in result["errors"]:
            print(f"- {error}")


if __name__ == "__main__":
    main()
