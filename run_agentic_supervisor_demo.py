import asyncio
import json

from orchestration.trace_logger import log_multi_agent_run
from orchestration.multi_agent_graph import multi_agent_graph
from orchestration.agentic_supervisor_runner import run_agentic_supervisor

def to_jsonable(obj):
    if obj is None:
        return None

    if isinstance(obj, dict):
        return {key: to_jsonable(value) for key, value in obj.items()}

    if isinstance(obj, list):
        return [to_jsonable(item) for item in obj]

    if hasattr(obj, "model_dump"):
        return to_jsonable(obj.model_dump())

    if hasattr(obj, "dict"):
        return to_jsonable(obj.dict())

    if hasattr(obj, "__dict__"):
        return {
            key: to_jsonable(value)
            for key, value in vars(obj).items()
            if not key.startswith("_")
        }

    return obj


async def main():
    question = (
        "The shipment step seems delayed. "
        "What should I check, and can I trigger a follow-up action?"
    )

    # First, use the existing deterministic graph to collect policy, tool plan, and evidence.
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
        final_answer=answer
    )

    print(json.dumps(to_jsonable(answer), indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    asyncio.run(main())