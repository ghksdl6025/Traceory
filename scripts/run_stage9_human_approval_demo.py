from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


import asyncio
import json

from orchestration.multi_agent_graph import multi_agent_graph
from orchestration.agentic_supervisor_runner import run_agentic_supervisor
from orchestration.trace_logger import log_multi_agent_run, to_jsonable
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
        action.execution_mode == "requires_human_approval" or risk.human_approval_required is True
    )

async def main():
    question = (
        "The shipment step seems delayed. "
        "What should I check, and can I trigger a follow-up action?"
    )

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

    log_multi_agent_run(
        trace_id=deterministic_state["trace_id"],
        user_input=question,
        evidence_policy=deterministic_state["evidence_policy"],
        tool_plan=deterministic_state["tool_plan"],
        collected_evidence=deterministic_state["collected_evidence"],
        deterministic_trace_events=deterministic_state["trace_events"],
        final_answer=answer,
    )

    print("\n" + "=" * 80)
    print("AGENTIC DIAGNOSIS ANSWER")
    print("=" * 80)
    print(json.dumps(to_jsonable(answer), indent=2, ensure_ascii=False, default=str))

    if not answer_requires_human_approval(answer):
        print("\nNo human approval is required. No action simulation will be created.")
        return

    async with ProcessMiningMCPClient(MCP_SERVER_URL) as client:
        approval = await client.create_approval_request(
            trace_id=answer.execution_trace_id,
            user_input=question,
            proposed_action=to_jsonable(answer.proposed_action),
            risk_assessment=to_jsonable(answer.risk_assessment),
        )
    print("\n" + "=" * 80)
    print("APPROVAL REQUEST CREATED")
    print("=" * 80)
    print(json.dumps(to_jsonable(approval), indent=2, ensure_ascii=False, default=str))

    decision = input("\nApprove simulated action? [y/N]: ").strip().lower()

    async with ProcessMiningMCPClient(MCP_SERVER_URL) as client:
        if decision == "y":
            decided = await client.record_approval_decision(
                approval_id=approval["approval_id"],
                approved=True,
                reason="User approved the simulated follow-up action.",
            )
        else:
            decided = await client.record_approval_decision(
                approval_id=approval["approval_id"],
                approved=False,
                reason="User rejected or skipped the simulated follow-up action.",
            )

        print("\n" + "=" * 80)
        print("APPROVAL DECISION RECORDED")
        print("=" * 80)
        print(
            json.dumps(decided,indent=2,ensure_ascii=False,default=str,
            )
        )


        execution_result = await client.simulate_action_execution(approval_id=decided["approval_id"])

    print("\n" + "=" * 80)
    print("SIMULATED ACTION EXECUTION RESULT")
    print("=" * 80)
    print(
        json.dumps(
            execution_result, indent=2, ensure_ascii=False, default=str
        )
    )


if __name__ == "__main__":
    asyncio.run(main())