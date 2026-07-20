from typing import Literal

from pydantic import BaseModel, Field

from tool_registry.schemas import ProposedAnalysisToolSpec, ApprovalRequirement, EvidenceType, ToolSafetyLevel
from tool_registry.registry import ToolRegistry

PROHIBITED_IMPLEMENTATION_TERMS = [
    "eval(",
    "exec(",
    "subprocess",
    "os.system",
    "os.remove",
    "os.rmdir",
    "shutil.rmtree",
    "open(",
    "requests.",
    "httpx.",
    "socket.",
]

class ProposalValidationIssue(BaseModel):
    severity: Literal["error", "warning"]
    field: str
    message: str


class ProposalValidationReport(BaseModel):
    is_valid: bool
    issues: list[ProposalValidationIssue] = Field(default_factory=list)

def validate_process_analysis_tool_proposal(
    proposal: ProposedAnalysisToolSpec,
    registry: ToolRegistry,
) -> ProposalValidationReport:
    """Validate a proposed process-analysis tool specification.

    This function validates metadata and safety constraints only.
    It does not execute pseudo-code, implementation notes, or any generated code.
    """

    issues: list[ProposalValidationIssue] = []

    existing_tool_names = {spec.name for spec in registry.list_tools(include_disabled=True)}

    if proposal.name in existing_tool_names:
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="name",
                message=f"Tool already exists in registry: {proposal.name}",
            )
        )

    if not proposal.method_basis.strip():
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="method_basis",
                message="Proposal must name the paper, documentation, or accepted process-mining method behind the algorithm.",
            )
        )

    if not proposal.source_references:
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="source_references",
                message="Proposal must include at least one supporting paper, documentation, or source reference.",
            )
        )

    if EvidenceType.EVENT_LOG not in proposal.required_evidence:
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="required_evidence",
                message="Process-analysis proposals must require event_log evidence.",
            )
        )

    if proposal.safety_level != ToolSafetyLevel.READ_ONLY:
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="safety_level",
                message="Phase 5B process-analysis proposals must be read_only.",
            )
        )

    if proposal.approval_requirement != ApprovalRequirement.NONE:
        issues.append(
            ProposalValidationIssue(
                severity="warning",
                field="approval_requirement",
                message=(
                    "Read-only process-analysis tools usually require no approval. "
                    "If approval is required, document why before implementation."
                ),
            )
        )

    if not proposal.test_cases:
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="test_cases",
                message="At least one sample test case is required.",
            )
        )

    if proposal.input_schema.get("type") != "object":
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="input_schema",
                message="input_schema must be a JSON object schema.",
            )
        )

    if proposal.output_schema.get("type") != "object":
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="output_schema",
                message="output_schema must be a JSON object schema.",
            )
        )

    combined_text = " ".join(
        text
        for text in [proposal.pseudo_code, proposal.implementation_notes]
        if text
    ).lower()

    for prohibited_term in PROHIBITED_IMPLEMENTATION_TERMS:
        if prohibited_term in combined_text:
            issues.append(
                ProposalValidationIssue(
                    severity="error",
                    field="implementation",
                    message=(
                        "Proposal contains prohibited implementation term: "
                        f"{prohibited_term}"
                    ),
                )
            )

    if not any(
        "does not execute business actions" in constraint.lower()
        for constraint in proposal.safety_constraints
    ):
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="safety_constraints",
                message=(
                    "Safety constraints must state that the tool does not execute "
                    "business actions."
                ),
            )
        )

    if not any(
        "does not modify source event logs" in constraint.lower()
        for constraint in proposal.safety_constraints
    ):
        issues.append(
            ProposalValidationIssue(
                severity="error",
                field="safety_constraints",
                message=(
                    "Safety constraints must state that the tool does not modify "
                    "source event logs."
                ),
            )
        )

    has_errors = any(issue.severity == "error" for issue in issues)

    return ProposalValidationReport(
        is_valid=not has_errors,
        issues=issues,
    )
