from pydantic import BaseModel

from tool_registry.schemas import (
    StoredToolProposal,
    ToolProposalStatus,
    ToolSpec,
)


class ToolSpecDraft(BaseModel):
    """Registry-compatible tool spec draft without an executable handler."""

    proposal_id: str
    tool_spec: ToolSpec
    handler_required: bool = True
    registration_allowed: bool = False
    notes: list[str]


def build_tool_spec_draft_from_approved_proposal(
    stored_proposal: StoredToolProposal,
) -> ToolSpecDraft:
    """Build a registry-compatible ToolSpec draft from an approved proposal.

    This function does not create executable code, does not create a handler,
    and does not register the tool. A developer must manually implement and
    review a handler before registration.
    """

    if stored_proposal.proposal.status != ToolProposalStatus.APPROVED:
        raise ValueError(
            "Only approved proposals can be converted into ToolSpec drafts."
        )

    proposal = stored_proposal.proposal

    tool_spec = ToolSpec(
        name=proposal.name,
        description=proposal.description,
        input_schema=proposal.input_schema,
        output_schema=proposal.output_schema,
        required_evidence=proposal.required_evidence,
        approval_requirement=proposal.approval_requirement,
        safety_level=proposal.safety_level,
        safety_constraints=proposal.safety_constraints,
        is_enabled=False,
    )

    return ToolSpecDraft(
        proposal_id=stored_proposal.proposal_id,
        tool_spec=tool_spec,
        handler_required=True,
        registration_allowed=False,
        notes=[
            "This is a ToolSpec draft only.",
            "No executable handler is included.",
            "The proposed tool is disabled by default.",
            "A developer must manually implement and review a handler.",
            "Do not register or execute this proposal automatically.",
        ],
    )