from typing import Any, Dict

from orchestration.multi_agent_graph import multi_agent_graph
from orchestration.analysis_planner import run_analysis_planner
from orchestration.agentic_supervisor_runner import run_agentic_supervisor
from orchestration.trace_logger import log_multi_agent_run, to_jsonable, utc_now_iso
from orchestration.action_approval import (
    answer_requires_human_approval as _answer_requires_human_approval,
)
from orchestration.action_governance import (
    enforce_governance_and_consistency,
    suppress_unrequested_action,
)


def answer_requires_human_approval(answer) -> bool:
    """Return whether the answer requires an application-layer approval."""
    return _answer_requires_human_approval(answer)


def _build_flow_result(
    question: str,
    deterministic_state: Dict[str, Any],
    answer: Any,
    agentic_answer_produced_at: str,
) -> Dict[str, Any]:
    return {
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
        "agentic_answer_produced_at": agentic_answer_produced_at,
    }


async def run_full_process_improvement_flow(
    question: str,
    event_log_path: str | None = None,
    documentation_path: str | None = None,
    analysis_context: Dict[str, Any] | None = None,
    model: str | None = None,
    raw_user_question: str | None = None,
) -> Dict[str, Any]:
    """
    Runs the full Process Improvement Agent flow.

    This is the reusable version of the Stage 9 demo:
    - deterministic evidence collection
    - agentic supervisor
    - trace logging
    - approval-required classification
    """

    agent_prompt_context = question
    effective_raw_user_question = (
        raw_user_question if raw_user_question is not None else question
    )

    evidence_policy, tool_plan = await run_analysis_planner(
        user_input=agent_prompt_context,
        analysis_context=analysis_context,
        model=model,
    )
    deterministic_state = await multi_agent_graph.ainvoke(
        {
            "user_input": agent_prompt_context,
            "raw_user_question": effective_raw_user_question,
            "conversation": [],
            "event_log_path": event_log_path,
            "documentation_path": documentation_path,
            "analysis_context": analysis_context or {},
            "evidence_policy": evidence_policy,
            "tool_plan": tool_plan,
        }
    )

    answer = await run_agentic_supervisor(
        user_input=agent_prompt_context,
        evidence_policy=deterministic_state["evidence_policy"],
        tool_plan=deterministic_state["tool_plan"],
        collected_evidence=deterministic_state["collected_evidence"],
        model=model,
        trace_id=deterministic_state["trace_id"],
        analysis_context=analysis_context,
        raw_user_question=effective_raw_user_question,
    )
    answer = enforce_governance_and_consistency(
        suppress_unrequested_action(
            answer,
            raw_user_question=effective_raw_user_question,
        )
    )

    agentic_answer_produced_at = utc_now_iso()
    
    log_multi_agent_run(
        trace_id=deterministic_state["trace_id"],
        user_input=effective_raw_user_question,
        evidence_policy=deterministic_state["evidence_policy"],
        tool_plan=deterministic_state["tool_plan"],
        collected_evidence=deterministic_state["collected_evidence"],
        deterministic_trace_events=deterministic_state["trace_events"],
        final_answer=answer,
    )

    result = _build_flow_result(
        question=effective_raw_user_question,
        deterministic_state=deterministic_state,
        answer=answer,
        agentic_answer_produced_at=agentic_answer_produced_at,
    )

    if answer.status == "blocked_by_risk":
        result["status"] = "blocked_by_risk"
        result["message"] = (
            "The proposed action was blocked because its risk assessment was missing. "
            "No approval request or simulation was created."
        )
        return result

    if not result["approval_required"]:
        result["status"] = "answered_without_approval"
        result["message"] = "No human approval was required. No action simulation was created."
        return result

    result["status"] = "approval_required"
    result["message"] = (
        "Human approval is required before the proposed simulation. "
        "No simulation or real business action has been executed."
    )
    return result
