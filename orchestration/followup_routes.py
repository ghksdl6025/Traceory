from pathlib import Path
from typing import Any

from pydantic import BaseModel

from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer, SupervisorNextStep

from tool_registry.proposal_converter import convert_tool_proposal_draft_to_spec
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_store import ToolProposalStore
from web_evidence.provider import WebEvidenceProvider
from web_evidence.schemas import ExternalWebSearchRequest

class FollowUpRouteResult(BaseModel):
    handled: bool
    route: str
    status: str
    message: str
    metadata: dict[str, Any] = {}

def handle_multi_agent_follow_up_route(
        *, answer: MultiAgentDiagnosisAnswer, proposal_store_path: Path,
        web_evidence_provider: WebEvidenceProvider | None = None
) -> FollowUpRouteResult:
    """Handle safe follow-up routes from a supervisor answer.
    This function may store a proposed tool specification for review. It must not execute proposed code, generate handlers, or register tools."""

    if answer.next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL:
        return _store_tool_proposal_from_answer(answer=answer, proposal_store_path=proposal_store_path)
    
    if answer.next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE:
        return _handle_web_evidence_request(
            answer=answer,
            web_evidence_provider=web_evidence_provider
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
            "proposal_store_path": str(proposal_store_path),
            "executable_code_generated": False,
            "tool_registered": False,
            "validation_report": stored_record.validation_report,
        },
    )

def _handle_web_evidence_request(
        *,
        answer: MultiAgentDiagnosisAnswer,
        web_evidence_provider: WebEvidenceProvider | None,
) -> FollowUpRouteResult:
    policy_result = answer.specialist_outputs.policy_retrieval

    if policy_result is None:
        return FollowUpRouteResult(
            handled=False,
            route="request_web_evidence",
            status="failed",
            message=(
                "Supervisor requested web evidence but no policy/RAG result "
                "was provided."
            ),
            metadata={
                "missing_items": answer.missing_items
            }
        )

    web_request = policy_result.web_evidence_request

    if not web_request.needs_web_evidence:
        external_missing_items = [
            item for item in answer.missing_items if "external" in item.lower()
        ]
        if external_missing_items:
            search_request = ExternalWebSearchRequest(
                query=external_missing_items[0],
                objective=external_missing_items[0],
                reason_internal_evidence_is_insufficient=(
                    "The supervisor marked external evidence as missing."
                ),
                required_source_type="reputable external web source",
                max_results=5,
            )
            if web_evidence_provider is None:
                return FollowUpRouteResult(
                    handled=True,
                    route="request_web_evidence",
                    status="pending",
                    message="Web evidence was requested, but no web evidence provider was configured.",
                    metadata={
                        "search_objective": search_request.objective,
                        "missing_items": answer.missing_items,
                    },
                )
            result = web_evidence_provider.search(search_request)
            return FollowUpRouteResult(
                handled=True,
                route="request_web_evidence",
                status=result.status,
                message=(
                    "External web evidence was retrieved through the configured provider. "
                    "Treat this as external_web evidence, not process evidence."
                ),
                metadata={
                    "web_evidence_result": result.model_dump(mode="json"),
                    "missing_items": answer.missing_items,
                },
            )
        return FollowUpRouteResult(
            handled=False,
            route="request_web_evidence",
            status="failed",
            message=(
                "Supervisor requested web evidence but the policy result did"
                "not include an active web evidence request."
            ),
            metadata={
                "missing_items":answer.missing_items
            }
        )
    
    if web_evidence_provider is None:
        return FollowUpRouteResult(
            handled=True,
            route="request_web_evidence",
            status="pending",
            message=(
                "Web evidence was requested, but no web evidence provider was "
                "configured."
            ),
            metadata={
                "search_objective": web_request.search_objective,
                "reason_internal_evidence_is_insufficient": (
                    web_request.why_internal_evidence_is_insufficient
                ),
                "required_source_type": web_request.required_source_type,
                "missing_items": answer.missing_items,
            },
        )

    search_request = ExternalWebSearchRequest(
        query=web_request.search_objective or answer.summary,
        objective=web_request.search_objective or answer.summary,
        reason_internal_evidence_is_insufficient=(
            web_request.why_internal_evidence_is_insufficient
            or "Internal evidence was insufficient."
        ),
        required_source_type=web_request.required_source_type,
        max_results=5,
    )

    result = web_evidence_provider.search(search_request)

    return FollowUpRouteResult(
        handled=True,
        route="request_web_evidence",
        status=result.status,
        message=(
            "External web evidence was retrieved through the configured provider. "
            "Treat this as external_web evidence, not process evidence."
        ),
        metadata={
            "web_evidence_result": result.model_dump(mode="json"),
            "missing_items": answer.missing_items,
        },
    )        
