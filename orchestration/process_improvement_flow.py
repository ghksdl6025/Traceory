import json
from typing import Any, Dict, Optional

from datetime import datetime, timezone
from orchestration.multi_agent_graph import multi_agent_graph
from orchestration.agentic_supervisor_runner import run_agentic_supervisor
from orchestration.trace_logger import log_multi_agent_run, to_jsonable, utc_now_iso
from mcp_client.process_mining_client import ProcessMiningMCPClient
from orchestration.evidence_collector import MCP_SERVER_URL


def answer_requires_human_approval(answer) -> bool:
    """
    Local check only.
    The actual approval creation / decision / simulated execution
    must go through MCP tools.
    """
    action = answer.proposed_action
    risk = answer.risk_assessment

    if action is None or risk is None:
        return False

    if action.action_type == "no_action":
        return False

    return (
        action.execution_mode == "requires_human_approval"
        or risk.human_approval_required is True
    )


async def run_full_process_improvement_flow(
    question: str,
    approval_decision: Optional[bool] = None,
    approval_reason: Optional[str] = None,
    interactive_approval: bool = True,
) -> Dict[str, Any]:
    """
    Runs the full Process Improvement Agent flow.

    This is the reusable version of the Stage 9 demo:
    - deterministic evidence collection
    - agentic supervisor
    - trace logging
    - approval request through MCP
    - human approval / rejection
    - simulated execution through MCP

    No real-world action is executed.
    """

    deterministic_state = await multi_agent_graph.ainvoke(
        {
            "user_input": question,
            "conversation": [],
        }
    )

    answer = await run_agentic_supervisor(
        user_input=question,
        evidence_policy=deterministic_state["evidence_policy"],
        tool_plan=deterministic_state["tool_plan"],
        collected_evidence=deterministic_state["collected_evidence"],
        trace_id=deterministic_state["trace_id"],
    )

    agentic_answer_produced_at = utc_now_iso()
    
    log_multi_agent_run(
        trace_id=deterministic_state["trace_id"],
        user_input=question,
        evidence_policy=deterministic_state["evidence_policy"],
        tool_plan=deterministic_state["tool_plan"],
        collected_evidence=deterministic_state["collected_evidence"],
        deterministic_trace_events=deterministic_state["trace_events"],
        final_answer=answer,
    )

    result: Dict[str, Any] = {
        "mode": "main_process_improvement",
        "trace_id": deterministic_state["trace_id"],
        "question": question,
        "deterministic_state": {
            "trace_id": deterministic_state["trace_id"],
            "evidence_policy": to_jsonable(deterministic_state["evidence_policy"]),
            "tool_plan": to_jsonable(deterministic_state["tool_plan"]),
            "collected_evidence": to_jsonable(deterministic_state["collected_evidence"]),
            "trace_events": to_jsonable(deterministic_state["trace_events"]),
        },
        "agentic_answer": to_jsonable(answer),
        "approval_required": answer_requires_human_approval(answer),
        "approval_request": None,
        "approval_decision": None,
        "execution_result": None,
        "agentic_answer_produced_at": agentic_answer_produced_at
    }

    if not result["approval_required"]:
        result["status"] = "answered_without_approval"
        result["message"] = "No human approval was required. No action simulation was created."
        return result

    async with ProcessMiningMCPClient(MCP_SERVER_URL) as client:
        approval = await client.create_approval_request(
            trace_id=answer.execution_trace_id,
            user_input=question,
            proposed_action=to_jsonable(answer.proposed_action),
            risk_assessment=to_jsonable(answer.risk_assessment),
        )

    result["approval_request"] = to_jsonable(approval)

    if approval_decision is None:
        if not interactive_approval:
            result["status"] = "waiting_for_approval_decision"
            result["message"] = "Approval request was created, but no approval decision was provided."
            return result

        decision = input("\nApprove simulated action? [y/N]: ").strip().lower()
        approval_decision = decision == "y"

    if approval_reason is None:
        if approval_decision:
            approval_reason = "User approved the simulated follow-up action."
        else:
            approval_reason = "User rejected or skipped the simulated follow-up action."

    async with ProcessMiningMCPClient(MCP_SERVER_URL) as client:
        decided = await client.record_approval_decision(
            approval_id=approval["approval_id"],
            approved=approval_decision,
            reason=approval_reason,
        )

        execution_result = await client.simulate_action_execution(
            approval_id=decided["approval_id"]
        )

    result["approval_decision"] = to_jsonable(decided)
    result["execution_result"] = to_jsonable(execution_result)

    if approval_decision:
        result["status"] = "simulated_action_completed"
    else:
        result["status"] = "simulated_action_rejected"

    return result


def print_full_process_improvement_result(result: Dict[str, Any]) -> None:
    print("\n" + "=" * 80)
    print("AGENTIC DIAGNOSIS ANSWER")
    print("=" * 80)
    print(
        json.dumps(
            result.get("agentic_answer"),
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )

    if not result.get("approval_required"):
        print("\nNo human approval is required. No action simulation will be created.")
        return

    print("\n" + "=" * 80)
    print("APPROVAL REQUEST CREATED")
    print("=" * 80)
    print(
        json.dumps(
            result.get("approval_request"),
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )

    print("\n" + "=" * 80)
    print("APPROVAL DECISION RECORDED")
    print("=" * 80)
    print(
        json.dumps(
            result.get("approval_decision"),
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )

    print("\n" + "=" * 80)
    print("SIMULATED ACTION EXECUTION RESULT")
    print("=" * 80)
    print(
        json.dumps(
            result.get("execution_result"),
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )