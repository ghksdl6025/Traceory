import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from tool_registry.proposal_validator import validate_process_analysis_tool_proposal
from tool_registry.registry import ToolRegistry
from tool_registry.schemas import (
    ProposalReviewDecision,
    ProposedAnalysisToolSpec,
    StoredToolProposal,
    ToolProposalReview,
    ToolProposalStatus
)


def _write_json_atomic(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class ToolProposalStore:
    """File-backed store for proposed process analysis tool specifications.
    
    This store does not execute proposals and does not register them automatically. It only stores proposal metadata, validation results, and human review decision."""
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def submit_proposal(
        self,
        proposal: ProposedAnalysisToolSpec,
        registry: ToolRegistry,
    ) -> StoredToolProposal:
        """Validate and store a proposed analysis tool."""

        validation_report = validate_process_analysis_tool_proposal(
            proposal=proposal,
            registry=registry,
        )

        stored_status = (
            ToolProposalStatus.PROPOSED
            if validation_report.is_valid
            else ToolProposalStatus.NEEDS_REVISION
        )

        stored_proposal = proposal.model_copy(
            update={"status": stored_status}
        )

        record = StoredToolProposal(
            proposal_id=uuid4().hex,
            proposal=stored_proposal,
            validation_report=validation_report.model_dump(mode="json"),
        )

        records = self.list_proposals()
        records.append(record)
        self._write_records(records)

        return record

    def list_proposals(self) -> list[StoredToolProposal]:
        """List all stored proposals."""

        if not self.path.exists():
            return []

        raw = json.loads(self.path.read_text(encoding="utf-8"))

        return [
            StoredToolProposal.model_validate(item)
            for item in raw
        ]

    def get_proposal(self, proposal_id: str) -> StoredToolProposal:
        """Get one proposal by id."""

        for record in self.list_proposals():
            if record.proposal_id == proposal_id:
                return record

        raise KeyError(f"Unknown proposal id: {proposal_id}")

    def add_review(
        self,
        proposal_id: str,
        *,
        reviewer: str,
        decision: ProposalReviewDecision,
        comment: str,
    ) -> StoredToolProposal:
        """Add a human review decision to a stored proposal."""

        records = self.list_proposals()
        updated_record: StoredToolProposal | None = None

        for index, record in enumerate(records):
            if record.proposal_id != proposal_id:
                continue

            review = ToolProposalReview(
                reviewer=reviewer,
                decision=decision,
                comment=comment,
            )

            reviews = [*record.reviews, review]

            if decision == ProposalReviewDecision.APPROVE:
                new_status = ToolProposalStatus.APPROVED
            elif decision == ProposalReviewDecision.REJECT:
                new_status = ToolProposalStatus.REJECTED
            else:
                new_status = ToolProposalStatus.NEEDS_REVISION

            updated_proposal = record.proposal.model_copy(
                update={"status": new_status}
            )

            updated_record = record.model_copy(
                update={
                    "proposal": updated_proposal,
                    "reviews": reviews,
                    "updated_at": datetime.now(UTC),
                }
            )

            records[index] = updated_record
            break

        if updated_record is None:
            raise KeyError(f"Unknown proposal id: {proposal_id}")

        self._write_records(records)

        return updated_record

    def _write_records(self, records: list[StoredToolProposal]) -> None:
        """Persist proposal records as JSON."""

        payload = [
            record.model_dump(mode="json")
            for record in records
        ]

        _write_json_atomic(self.path, payload)
