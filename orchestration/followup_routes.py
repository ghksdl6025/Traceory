from pathlib import Path
from typing import Any

from pydantic import BaseModel

from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer, SupervisorNextStep

from tool_registry.proposal_converter import convert_tool_proposal_draft_to_spec
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_store import ToolProposalStore

class FollowUpRouteResult(BaseModel):
    handled: bool
    route: str
    status: str
    message: str
    metadata: dict[str, Any] = {}

def handle_multi_agent_follow_up_route(
        *, answer: MultiAgentDiagnosisAnswer, proposal_store_path: Path,
) -> FollowUpRouteResult:
    """Handle safe follow-up routes from a supervisor answer.
    This function may store a proposed tool specification for review. It must not execute proposed code, generate handlers, or register tools."""

    if answer.next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL:
        return _store_tool_proposal_from_answer(answer=answer, proposal_store_path=proposal_store_path)
    
    if answer.next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE:
        return FollowUpRouteResult(
            handled=True,
            route = "request_web_evidence",
            status = "pending",
            message = (
                "Web evidence was requested, but the web evidence interface "
                "is not implemented yet."
            ),
            metadata={
                "missing_items": answer.missing_items
            }
        )
    
    return FollowUpRouteResult(
        handled=False,
        route="none",
        status="skipped",
        message="No follow-up route was required.",
        metadata={
            "next_step": answer
        }
    )

def _store_tool_proposal_from_answer(
        *, answer: MultiAgentDiagnosisAnswer, proposal_store_path: Path,
) -> FollowUpRouteResult:
    process_result = answer.specialist_outputs.process_analysis

    if process_result is None:
        return FollowUpRouteResult(
            handled=False,
            route="store_tool_proposal",
            status="failed",
            message="Supervisor requested tool proposal storage but no process analysis result was provided.",
        )

    tool_gap = process_result.tool_gap

    if not tool_gap.is_tool_gap:
        return FollowUpRouteResult(
            handled=False,
            route="store_tool_proposal",
            status="failed",
            message="Supervisor requested tool proposal storage but process result did not report a tool gap.",
        )

    if tool_gap.proposed_tool_draft is None:
        return FollowUpRouteResult(
            handled=False,
            route="store_tool_proposal",
            status="failed",
            message="Process result reported a tool gap but did not include a proposed_tool_draft.",
        )

    backend_proposal = convert_tool_proposal_draft_to_spec(
        tool_gap.proposed_tool_draft
    )

    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(proposal_store_path)

    stored_record = store.submit_proposal(
        proposal=backend_proposal,
        registry=registry,
    )

    return FollowUpRouteResult(
        handled=True,
        route="store_tool_proposal",
        status="stored",
        message=(
            "Stored proposed process-analysis tool for human review. "
            "No code was executed, no handler was generated, and no tool was registered."
        ),
        metadata={
            "proposal_id": stored_record.proposal_id,
            "proposal_status": stored_record.proposal.status,
            "proposed_tool_name": stored_record.proposal.name,
            "validation_report": stored_record.validation_report,
        },
    )
