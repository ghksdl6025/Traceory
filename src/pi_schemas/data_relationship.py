"""Structured output for the business-file relationship specialist."""

from pydantic import BaseModel, Field


class RelationshipHypothesis(BaseModel):
    left_log_id: str
    left_column: str
    right_log_id: str
    right_column: str
    rationale: str = ""


class ProcessHypothesis(BaseModel):
    title: str
    summary: str
    source_log_ids: list[str] = Field(min_length=1)
    case_id_description: str = ""


class DataRelationshipAgentOutput(BaseModel):
    relationship_hypotheses: list[RelationshipHypothesis] = Field(default_factory=list)
    process_hypotheses: list[ProcessHypothesis] = Field(default_factory=list)
