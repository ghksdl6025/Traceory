from pi_schemas.multi_agent import (
    MultiAgentDiagnosisAnswer,
    ProcessAnalysisResult,
    ProcessAnalysisToolProposalDraft,
    SpecialistOutputs,
    SupervisorNextStep,
    ToolGapAssessment,
    ToolOutputFieldSpec,
    ToolParameterSpec,
    ToolProposalTestCaseDraft,
    ToolProposalTestInputValue,
)
from tool_registry.schemas import (
    EvidenceType,
    ProposedAnalysisToolSpec,
    ProposedToolTestCase,
)


def make_process_analysis_tool_proposal_draft(
    name: str = "detect_rework_loops",
) -> ProcessAnalysisToolProposalDraft:
    return ProcessAnalysisToolProposalDraft(
        name=name,
        description="Detect repeated activity loops within cases.",
        rationale="Rework loops can indicate process inefficiency.",
        method_basis="PM4Py variant statistics with repeated-activity analysis.",
        source_references=[
            "Berti, van Zelst, van der Aalst (2019), Process Mining for Python (PM4Py).",
            "PM4Py case_statistics.get_variant_statistics documentation.",
        ],
        input_parameters=[
            ToolParameterSpec(
                name="activity",
                data_type="string",
                description="Activity to inspect for repeated occurrences.",
            )
        ],
        output_fields=[
            ToolOutputFieldSpec(
                name="cases",
                data_type="array",
                description="Cases with repeated activity loops.",
            ),
            ToolOutputFieldSpec(
                name="count",
                data_type="integer",
                description="Number of matching cases.",
            ),
        ],
        safety_constraints=[
            "Read-only process analysis tool.",
            "Does not execute business actions.",
            "Does not modify source event logs.",
        ],
        pseudo_code="Count repeated activity occurrences per case.",
        test_cases=[
            ToolProposalTestCaseDraft(
                name="detect repeated approval",
                input_values=[
                    ToolProposalTestInputValue(
                        name="activity",
                        value="Approve Order",
                    )
                ],
                expected_output_description=(
                    "Returns cases where Approve Order appears more than once."
                ),
            )
        ],
    )


def make_backend_proposed_analysis_tool_spec(
    name: str = "detect_rework_loops",
) -> ProposedAnalysisToolSpec:
    return ProposedAnalysisToolSpec(
        name=name,
        description="Detect repeated activity loops within cases.",
        rationale="Rework loops can indicate process inefficiency.",
        method_basis="PM4Py variant statistics with repeated-activity analysis.",
        source_references=[
            "Berti, van Zelst, van der Aalst (2019), Process Mining for Python (PM4Py).",
            "PM4Py case_statistics.get_variant_statistics documentation.",
        ],
        input_schema={
            "type": "object",
            "properties": {"activity": {"type": "string"}},
            "required": ["activity"],
        },
        output_schema={
            "type": "object",
            "properties": {"cases": {"type": "array"}, "count": {"type": "integer"}},
        },
        required_evidence=[EvidenceType.EVENT_LOG],
        safety_constraints=[
            "Read-only process analysis tool.",
            "Does not execute business actions.",
            "Does not modify source event logs.",
        ],
        pseudo_code="Count repeated activity occurrences per case.",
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


def make_process_result_with_tool_gap(
    *,
    draft: ProcessAnalysisToolProposalDraft | None = None,
) -> ProcessAnalysisResult:
    return ProcessAnalysisResult(
        status="needs_new_tool",
        relevant_step="shipment approval",
        tool_gap=ToolGapAssessment(
            is_tool_gap=True,
            missing_capability="Detect repeated activity loops.",
            why_existing_tools_are_insufficient=(
                "Existing tools compute timings but not rework loops."
            ),
            proposed_tool_draft=(
                draft
                if draft is not None
                else make_process_analysis_tool_proposal_draft()
            ),
        ),
        confidence="medium",
    )


def make_supervisor_answer_store_tool_proposal(
    process_result: ProcessAnalysisResult | None = None,
) -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status="needs_tool_proposal",
        summary="A new read-only analysis tool is needed.",
        process_finding="Existing tools cannot detect rework loops.",
        recommended_next_check="Store the proposal for human review.",
        confidence="medium",
        execution_trace_id="trace-123",
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        missing_items=["rework loop detection"],
        specialist_outputs=SpecialistOutputs(process_analysis=process_result),
    )
