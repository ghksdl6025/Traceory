from pi_schemas.specialist_outputs import (
    ActionPlannerResult,
    ActionProposal,
    EvidenceReference,
    EvidenceSourceType,
    PolicyRagResult,
    ProcessAnalystResult,
    RiskAssessmentResult,
    RiskFlag,
    SpecialistStatus,
    SupervisorIntegratedAnswer,
    SupervisorNextStep,
    ToolGapAssessment,
    WebEvidenceRequest,
)
from tool_registry.schemas import (
    EvidenceType,
    ProposedAnalysisToolSpec,
    ProposedToolTestCase,
    ToolSafetyLevel,
)


def make_proposed_tool_spec() -> ProposedAnalysisToolSpec:
    return ProposedAnalysisToolSpec(
        name="detect_rework_loops",
        description="Detect repeated activity loops within cases.",
        rationale="Repeated activities can indicate rework.",
        input_schema={
            "type": "object",
            "properties": {"activity": {"type": "string"}},
            "required": ["activity"],
        },
        output_schema={
            "type": "object",
            "properties": {"cases": {"type": "array"}},
        },
        required_evidence=[EvidenceType.EVENT_LOG],
        safety_level=ToolSafetyLevel.READ_ONLY,
        safety_constraints=[
            "Read-only process analysis tool.",
            "Does not execute business actions.",
            "Does not modify source event logs.",
        ],
        test_cases=[
            ProposedToolTestCase(
                name="sample repeated activity",
                input={"activity": "Approve Order"},
                expected_output_description="Returns cases with repeated approvals.",
            )
        ],
    )


def test_process_analyst_result_can_report_tool_gap():
    proposed_tool = make_proposed_tool_spec()

    result = ProcessAnalystResult(
        status=SpecialistStatus.NEEDS_NEW_TOOL,
        summary="Existing tools cannot detect rework loops.",
        process_findings=[],
        evidence=[
            EvidenceReference(
                source_type=EvidenceSourceType.EVENT_LOG,
                source_name="sample_log.csv",
                summary="Case-level event log is available.",
            )
        ],
        tool_gap=ToolGapAssessment(
            is_tool_gap=True,
            missing_capability="Detect repeated activity loops.",
            why_existing_tools_are_insufficient=(
                "Available tools compute waiting times and case durations, "
                "but do not detect repeated activity sequences."
            ),
            proposed_tool_spec=proposed_tool,
        ),
    )

    assert result.status == SpecialistStatus.NEEDS_NEW_TOOL
    assert result.tool_gap.is_tool_gap is True
    assert result.tool_gap.proposed_tool_spec.name == "detect_rework_loops"


def test_policy_rag_result_can_request_web_evidence():
    result = PolicyRagResult(
        status=SpecialistStatus.NEEDS_WEB_EVIDENCE,
        summary="Internal policy defines SLA but not general root causes.",
        policy_findings=[
            "Shipment should happen within 24-48 hours after approval."
        ],
        evidence=[
            EvidenceReference(
                source_type=EvidenceSourceType.PROCESS_DOCUMENTATION,
                source_name="process_policy.md",
                summary="Shipment SLA found.",
                provenance="chunk:shipment_preparation",
            )
        ],
        web_evidence_request=WebEvidenceRequest(
            needs_web_evidence=True,
            search_objective="Find external best practices for shipment delay root-cause analysis.",
            why_internal_evidence_is_insufficient=(
                "Internal documentation only contains SLA thresholds."
            ),
            required_source_type="reputable operations or logistics source",
        ),
    )

    assert result.status == SpecialistStatus.NEEDS_WEB_EVIDENCE
    assert result.web_evidence_request.needs_web_evidence is True


def test_action_planner_result_does_not_execute_actions():
    result = ActionPlannerResult(
        status=SpecialistStatus.COMPLETED,
        summary="A follow-up action can be proposed.",
        proposed_actions=[
            ActionProposal(
                action_type="create_follow_up_task",
                description="Create a warehouse follow-up task for delayed shipments.",
                target_object="shipment",
                requires_execution=True,
                simulated_only=True,
            )
        ],
    )

    assert result.proposed_actions[0].requires_execution is True
    assert result.proposed_actions[0].simulated_only is True


def test_risk_assessment_result_flags_human_approval():
    result = RiskAssessmentResult(
        status=SpecialistStatus.COMPLETED,
        summary="The proposed follow-up action touches order data.",
        risk_flags=[
            RiskFlag(
                name="order_data_access",
                severity="medium",
                reason="The action references customer/order records.",
            )
        ],
        human_approval_required=True,
        audit_log_required=True,
    )

    assert result.human_approval_required is True
    assert result.audit_log_required is True


def test_supervisor_integrated_answer_can_route_to_tool_proposal():
    process_result = ProcessAnalystResult(
        status=SpecialistStatus.NEEDS_NEW_TOOL,
        summary="A rework-loop analysis tool is missing.",
        tool_gap=ToolGapAssessment(
            is_tool_gap=True,
            missing_capability="Detect repeated activity loops.",
            proposed_tool_spec=make_proposed_tool_spec(),
        ),
    )

    answer = SupervisorIntegratedAnswer(
        summary="The current registry lacks a rework-loop analysis capability.",
        process_result=process_result,
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        missing_items=["rework-loop analysis tool"],
        confidence="medium",
    )

    assert answer.next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL
    assert answer.final_answer_ready is False
    assert answer.process_result.tool_gap.proposed_tool_spec.name == "detect_rework_loops"