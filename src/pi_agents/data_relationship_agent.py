"""Agent that proposes business-file relationships for deterministic validation."""

from agents import Agent, AgentOutputSchema

from pi_schemas.data_relationship import DataRelationshipAgentOutput


data_relationship_agent = Agent(
    name="Data Relationship Specialist",
    instructions=(
        "Inspect compact metadata for uploaded business files. Propose plausible "
        "case identifiers, cross-file relationships, and user-recognizable process "
        "combinations. Treat every proposal as a hypothesis: never claim that a "
        "relationship is proven, never calculate metrics, and never invent files or "
        "columns. Use only supplied log IDs and exact column names. Prefer relationships "
        "that could connect dated business history. Exclude planned, scheduled, due, and "
        "modified dates as actual events. Return at most 12 relationship hypotheses and "
        "at most 5 distinct process hypotheses. Return only the structured output."
    ),
    output_type=AgentOutputSchema(DataRelationshipAgentOutput, strict_json_schema=False),
)
