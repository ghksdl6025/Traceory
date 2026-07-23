from pathlib import Path
from typing import Any

from pi_schemas.multi_agent import ProcessAnalysisResult
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_converter import convert_tool_proposal_draft_to_spec
from tool_registry.proposal_store import ToolProposalStore


def store_agent_generated_tool_proposal(
    *,
    process_result: ProcessAnalysisResult,
    store_path: Path,
) -> dict[str, Any]:
    """Validate and store an agent-generated tool proposal for human review only."""

    if not process_result.tool_gap.is_tool_gap:
        return {
            "stored": False,
            "reason": "Process result did not report a tool gap.",
            "process_result": process_result.model_dump(mode="json"),
        }

    proposed_tool_draft = process_result.tool_gap.proposed_tool_draft

    if proposed_tool_draft is None:
        return {
            "stored": False,
            "reason": "Process result reported a tool gap but did not include a proposed_tool_draft.",
            "process_result": process_result.model_dump(mode="json"),
        }

    backend_proposal = convert_tool_proposal_draft_to_spec(proposed_tool_draft)

    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(store_path)
    stored_record = store.submit_proposal(
        proposal=backend_proposal,
        registry=registry,
    )

    return {
        "stored": True,
        "proposal_id": stored_record.proposal_id,
        "proposal_status": stored_record.proposal.status,
        "validation_report": stored_record.validation_report,
        "proposed_tool_name": stored_record.proposal.name,
        "process_result": process_result.model_dump(mode="json"),
        "safety_note": (
            "The agent-generated proposal was stored for review only. "
            "No code was executed, no handler was generated, and the tool was not "
            "registered in the active registry."
        ),
    }
