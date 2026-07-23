from dataclasses import dataclass


@dataclass
class EvidencePolicy:
    """Evidence requirements derived from the validated head-planner output."""

    needs_event_log: bool
    needs_waiting_time: bool
    needs_case_level_analysis: bool
    needs_documentation: bool
    needs_clarification_check: bool
    reason: str
