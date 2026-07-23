import re
from typing import Any

from pi_schemas.multi_agent import ProcessAnalysisToolProposalDraft
from tool_registry.schemas import (
    EvidenceType,
    ProposedAnalysisToolSpec,
    ProposedToolTestCase,
)


REQUIRED_PROCESS_TOOL_SAFETY_CONSTRAINTS = [
    "Read-only process analysis tool.",
    "Does not execute business actions.",
    "Does not modify source event logs.",
]


def _json_schema_property(data_type: str, description: str) -> dict[str, Any]:
    return {
        "type": data_type,
        "description": description,
    }


def _deduplicate_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []

    for value in values:
        if value in seen:
            continue

        seen.add(value)
        result.append(value)

    return result


def _snake_case_tool_name(value: str) -> str:
    name = re.sub(r"[^a-zA-Z0-9]+", "_", value).strip("_").lower()
    name = re.sub(r"_+", "_", name)
    return name or "proposed_process_analysis_tool"


def convert_tool_proposal_draft_to_spec(
    draft: ProcessAnalysisToolProposalDraft,
) -> ProposedAnalysisToolSpec:
    """Convert an agent-facing draft into a backend proposal spec."""

    input_properties = {
        parameter.name: _json_schema_property(
            parameter.data_type,
            parameter.description,
        )
        for parameter in draft.input_parameters
    }

    required_inputs = [
        parameter.name
        for parameter in draft.input_parameters
        if parameter.required
    ]

    output_properties = {
        field.name: _json_schema_property(
            field.data_type,
            field.description,
        )
        for field in draft.output_fields
    }

    safety_constraints = _deduplicate_strings(
        [
            *draft.safety_constraints,
            *REQUIRED_PROCESS_TOOL_SAFETY_CONSTRAINTS,
        ]
    )

    test_cases = [
        ProposedToolTestCase(
            name=test_case.name,
            input={
                input_value.name: input_value.value
                for input_value in test_case.input_values
            },
            expected_output_description=test_case.expected_output_description,
        )
        for test_case in draft.test_cases
    ]

    return ProposedAnalysisToolSpec(
        name=_snake_case_tool_name(draft.name),
        description=draft.description,
        rationale=draft.rationale,
        method_basis=draft.method_basis,
        source_references=draft.source_references,
        input_schema={
            "type": "object",
            "properties": input_properties,
            "required": required_inputs,
        },
        output_schema={
            "type": "object",
            "properties": output_properties,
        },
        required_evidence=[EvidenceType.EVENT_LOG],
        safety_constraints=safety_constraints,
        pseudo_code=draft.pseudo_code,
        implementation_notes=draft.implementation_notes,
        test_cases=test_cases,
    )
