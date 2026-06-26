from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


import asyncio
import json

from orchestration.multi_agent_graph import multi_agent_graph
from orchestration.agentic_supervisor_runner import run_agentic_supervisor
from orchestration.trace_logger import log_multi_agent_run, to_jsonable
from orchestration.action_approval import (
    answer_requires_human_approval,
    create_approval_request,
    record_approval_decision,
    simulate_action_execution,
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

    approval = create_approval_request(
        answer=answer,
        user_input=question,
    )

    print("\n" + "=" * 80)
    print("APPROVAL REQUEST CREATED")
    print("=" * 80)
    print(json.dumps(to_jsonable(approval), indent=2, ensure_ascii=False, default=str))

    decision = input("\nApprove simulated action? [y/N]: ").strip().lower()

    if decision == "y":
        decided = record_approval_decision(
            approval=approval,
            approved=True,
            reason="User approved the simulated follow-up action.",
        )
    else:
        decided = record_approval_decision(
            approval=approval,
            approved=False,
            reason="User rejected or skipped the simulated follow-up action.",
        )

    execution_result = simulate_action_execution(decided)

    print("\n" + "=" * 80)
    print("SIMULATED ACTION EXECUTION RESULT")
    print("=" * 80)
    print(
        json.dumps(
            to_jsonable(execution_result),
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())