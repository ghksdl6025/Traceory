from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import json
from typing import Any

from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_exporter import build_tool_spec_draft_from_approved_proposal
from tool_registry.proposal_store import ToolProposalStore
from tool_registry.schemas import (
    EvidenceType,
    ProposalReviewDecision,
    ProposedAnalysisToolSpec,
    ProposedToolTestCase,
)


DEFAULT_STORE_PATH = Path("logs/tool_proposal_demo.json")


def build_sample_proposal() -> ProposedAnalysisToolSpec:
    """Build a sample process-analysis tool proposal.

    This is only a specification. It is not executable code.
    """

    return ProposedAnalysisToolSpec(
        name="detect_rework_loops",
        description="Detect repeated activity loops within cases.",
        rationale=(
            "Repeated activities within the same case can indicate rework, "
            "quality issues, or unnecessary process repetition."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "activity": {"type": "string"},
            },
            "required": ["activity"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "cases": {"type": "array"},
                "count": {"type": "integer"},
            },
        },
        required_evidence=[EvidenceType.EVENT_LOG],
        safety_constraints=[
            "Read-only process analysis tool.",
            "Does not execute business actions.",
            "Does not modify source event logs.",
        ],
        pseudo_code=(
            "For each case, count occurrences of the selected activity. "
            "Return cases where the selected activity appears more than once."
        ),
        test_cases=[
            ProposedToolTestCase(
                name="detect repeated approval",
                input={"activity": "Approve Order"},
                expected_output_description=(
                    "Returns cases where Approve Order appears more than once."
                ),
            )
        ],
    )


def run_demo_tool_proposal_flow(
    *,
    store_path: Path,
    reviewer: str = "human_reviewer",
    review_comment: str = "Approved for implementation planning.",
) -> dict[str, Any]:
    """Run the safe proposal flow demo.

    The flow validates, stores, reviews, and exports a disabled ToolSpec draft.
    It does not execute proposed code and does not register the proposed tool.
    """

    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(store_path)

    proposal = build_sample_proposal()
    submitted = store.submit_proposal(proposal, registry)

    approved = store.add_review(
        submitted.proposal_id,
        reviewer=reviewer,
        decision=ProposalReviewDecision.APPROVE,
        comment=review_comment,
    )

    draft = build_tool_spec_draft_from_approved_proposal(approved)

    return {
        "proposal_id": approved.proposal_id,
        "proposal_status": approved.proposal.status,
        "validation_report": approved.validation_report,
        "review_count": len(approved.reviews),
        "tool_spec_draft": draft.model_dump(mode="json"),
        "safety_note": (
            "This demo does not execute proposed code, does not create a handler, "
            "and does not register the proposed tool automatically."
        ),
    }


def print_human_readable_result(result: dict[str, Any]) -> None:
    """Print a compact human-readable demo result."""

    draft = result["tool_spec_draft"]
    tool_spec = draft["tool_spec"]

    print("Tool proposal demo completed.")
    print(f"Proposal ID: {result['proposal_id']}")
    print(f"Proposal status: {result['proposal_status']}")
    print(f"Validation valid: {result['validation_report']['is_valid']}")
    print(f"Review count: {result['review_count']}")
    print()
    print("Exported ToolSpec draft:")
    print(f"- Name: {tool_spec['name']}")
    print(f"- Description: {tool_spec['description']}")
    print(f"- Required evidence: {', '.join(tool_spec['required_evidence'])}")
    print(f"- Approval requirement: {tool_spec['approval_requirement']}")
    print(f"- Safety level: {tool_spec['safety_level']}")
    print(f"- Enabled: {tool_spec['is_enabled']}")
    print(f"- Handler required: {draft['handler_required']}")
    print(f"- Registration allowed: {draft['registration_allowed']}")
    print()
    print(result["safety_note"])


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Demo the safe process-analysis tool proposal flow."
    )
    parser.add_argument(
        "--store-path",
        type=Path,
        default=DEFAULT_STORE_PATH,
        help="Path to the file-backed proposal store.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the demo proposal store before running.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the demo result as JSON.",
    )

    args = parser.parse_args()

    if args.reset and args.store_path.exists():
        args.store_path.unlink()

    result = run_demo_tool_proposal_flow(store_path=args.store_path)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_human_readable_result(result)


if __name__ == "__main__":
    main()