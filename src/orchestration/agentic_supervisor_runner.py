import json
from typing import Any, Dict

from agents import Runner

from pi_agents.multi_agent_agents import build_supervisor_agent

from orchestration.action_governance import (
    enforce_governance_and_consistency,
    suppress_unrequested_action,
)
from orchestration.trace_logger import to_jsonable

async def run_agentic_supervisor(
        user_input: str,
        evidence_policy: Dict[str, Any],
        tool_plan: Dict[str, Any],
        collected_evidence: Dict[str, Any],
        trace_id: str,
        analysis_context: Dict[str, Any] | None = None,
        model: str | None = None,
        raw_user_question: str | None = None,
):
    payload = {
        "user_input": user_input,
        "trace_id": trace_id,
        "evidence_policy": to_jsonable(evidence_policy),
        "tool_plan": to_jsonable(tool_plan),
        "collected_evidence": to_jsonable(collected_evidence),
        "analysis_context": to_jsonable(analysis_context or {}),
        "instruction": (
            "Use the specialist tools to produce a final structured diagnosis. "
            "Do not invent evidence. "
            "Use server-resolved Process Story observations as verified internal observations, "
            "but keep its lead_inference explicitly unconfirmed. Select only specialists needed "
            "to test the current question, limitations, counterevidence, and alternatives. "
            "Do not claim that any action has been executed. "
            "If the user asks for external, current, industry, benchmark, market, or general "
            "common-cause "
            "evidence, internal process logs and internal policy documents are not enough "
            "for a final answer. In that case, preserve the internal findings but return "
            "status='needs_web_evidence', next_step='request_web_evidence', "
            "final_answer_ready=false, and include a policy_retrieval.web_evidence_request "
            "with needs_web_evidence=true. Do not claim internal policy proves external causes. "
            "If the process analyst reports status='needs_new_tool' or "
            "tool_gap.is_tool_gap=true with a proposed_tool_draft, do not finalize the answer. "
            "If collected_evidence contains rework_loops, treat loop/rework analysis evidence as available "
            "and do not request a new loop-detection tool for that same question. "
            "Return status='needs_tool_proposal', next_step='store_tool_proposal', "
            "final_answer_ready=false, and explain that the proposed read-only analysis tool "
            "must be stored for human/developer review only, not executed or registered. "
            "Treat registered_tool_catalog as the available analysis capability list. "
            "Request a new tool only when no registered tool and no successful collected evidence can answer the question. "
            "If an operational action requires approval, return status='approval_required', "
            "next_step='request_human_approval', final_answer_ready=false, and clearly state "
            "that no real business action has occurred."
        ),
    }

    result = await Runner.run(
        build_supervisor_agent(model),
        input=json.dumps(payload, ensure_ascii=False, default=str),
        max_turns=8,
    )

    answer = result.final_output
    if raw_user_question is not None:
        answer = suppress_unrequested_action(
            answer,
            raw_user_question=raw_user_question,
        )
    answer = enforce_governance_and_consistency(answer)
    evidence_keys = [
        key for key in collected_evidence
        if key not in {"tool_source", "mcp_server_url", "collection_notes", "analysis_plan", "tool_calls"}
    ]
    return answer.model_copy(
        update={
            "analysis_plan": to_jsonable(tool_plan),
            "evidence_context": {
                **to_jsonable(analysis_context or {}),
                "evidence_keys": evidence_keys,
                "tool_calls": to_jsonable(collected_evidence.get("tool_calls", [])),
                "tool_source": collected_evidence.get("tool_source"),
            },
        }
    )
