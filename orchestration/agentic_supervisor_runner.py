import json
from typing import Any, Dict

from agents import Runner

from pi_agents.multi_agent_agents import supervisor_agent

from orchestration.action_governance import enforce_governance_and_consistency

def to_jsonable(obj: Any) -> Any:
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

async def run_agentic_supervisor(
        user_input: str,
        evidence_policy: Dict[str, Any],
        tool_plan: Dict[str, Any],
        collected_evidence: Dict[str, Any],
        trace_id: str,
):
    payload = {
        "user_input": user_input,
        "trace_id": trace_id,
        "evidence_policy": to_jsonable(evidence_policy),
        "tool_plan": to_jsonable(tool_plan),
        "collected_evidence": to_jsonable(collected_evidence),
        "instruction": (
            "Use the specialist tools to produce a final structured diagnosis. "
            "Do not invent evidence. "
            "Do not claim that any action has been executed. "
            "If the user asks for external, current, industry, benchmark, market, "
            "supplier, carrier, logistics, warehouse-fulfillment, or general common-cause "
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
            "If an operational action requires approval, return status='approval_required', "
            "next_step='request_human_approval', final_answer_ready=false, and clearly state "
            "that no real business action has occurred."
        ),
    }

    result = await Runner.run(
        supervisor_agent,
        input=json.dumps(payload, ensure_ascii=False, default=str),
        max_turns=8,
    )

    return enforce_governance_and_consistency(result.final_output)
