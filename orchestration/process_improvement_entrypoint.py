from typing import Any, Dict, Optional

from agents import Runner

from uuid import uuid4

from pi_agents.entry_router_agent import entry_router_agent
from pi_agents.handoff_agents import policy_handoff_agent, risk_handoff_agent, action_handoff_agent, process_handoff_agent
from pi_schemas.router import RouteDecision
from orchestration.process_improvement_flow import run_full_process_improvement_flow
from orchestration.trace_logger import utc_now_iso, log_entrypoint_run

def to_jsonable(obj: Any) -> Any:
    if obj is None:
        return None

    if isinstance(obj, type):
        return str(obj)

    if isinstance(obj, dict):
        return {key: to_jsonable(value) for key, value in obj.items()}

    if isinstance(obj, list):
        return [to_jsonable(item) for item in obj]

    if isinstance(obj, tuple):
        return [to_jsonable(item) for item in obj]

    if hasattr(obj, "model_dump") and not isinstance(obj, type):
        try:
            return to_jsonable(obj.model_dump())
        except TypeError:
            return str(obj)

    if hasattr(obj, "dict") and not isinstance(obj, type):
        try:
            return to_jsonable(obj.dict())
        except TypeError:
            return str(obj)

    if hasattr(obj, "__dict__") and not isinstance(obj, type):
        return {
            key: to_jsonable(value)
            for key, value in vars(obj).items()
            if not key.startswith("_")
        }

    return obj


async def route_question(question: str) -> RouteDecision:
    result = await Runner.run(
        entry_router_agent,
        input=question,
        max_turns=3,
    )

    route_decision = result.final_output

    if isinstance(route_decision, RouteDecision):
        return route_decision

    return RouteDecision.model_validate(to_jsonable(route_decision))


async def run_specialist_handoff(question: str, specialist_type: str) -> Dict[str, Any]:
    specialist_agents = {
        "policy": policy_handoff_agent,
        "risk": risk_handoff_agent,
        "action": action_handoff_agent,
        "process": process_handoff_agent
    }

    specialist_agent = specialist_agents.get(specialist_type)

    if specialist_agent is None:
        return {
            "mode": "specialist_handoff",
            "status": "needs_clarification",
            "message": f"Unknown specialist type: {specialist_type}",
            "question": question
        }
    
    result = await Runner.run(
        specialist_agent,
        input=question,
        max_turns=3,
    )

    return {
        "mode": "specialist_handoff",
        "selected_specialist": specialist_type,
        "answer": to_jsonable(result.final_output),
        "new_item_types": [type(item).__name__ for item in result.new_items],
    }


async def run_process_improvement_entrypoint(
    question: str,
    approval_decision: Optional[bool] = None,
    approval_reason: Optional[str] = None,
    interactive_approval: bool = True,
) -> Dict[str, Any]:
    entry_trace_id = f"entry_{uuid4().hex[:8]}"
    started_at = utc_now_iso()

    route_decision = await route_question(question)
    route_decided_at = utc_now_iso()

    route_execution_started_at = utc_now_iso()

    if route_decision.route == "main_process_improvement":
        routed_result = await run_full_process_improvement_flow(
            question=question,
            approval_decision=approval_decision,
            approval_reason=approval_reason,
            interactive_approval=interactive_approval,
        )

    elif route_decision.route == "specialist_handoff":
        routed_result = await run_specialist_handoff(question, specialist_type=route_decision.specialist_type)

    else:
        routed_result = {
            "mode": "needs_clarification",
            "status": "needs_clarification",
            "message": route_decision.reason,
            "question": question,
        }

    completed_at = utc_now_iso()

    entry_point_result = {
        "entry_trace_id": entry_trace_id,
        "question": question,
        "route_decision": route_decision.model_dump(),
        "routed_result": routed_result,
    }

    log_entrypoint_run(entry_trace_id=entry_trace_id, user_input=question, route_decision=route_decision, routed_result=routed_result, started_at=started_at, route_decided_at=route_decided_at, route_execution_started_at=route_execution_started_at, completed_at=completed_at)

    return entry_point_result
