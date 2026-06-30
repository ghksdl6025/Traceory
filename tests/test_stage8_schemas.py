from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


from pi_schemas.common import EvidenceItem
from pi_schemas.multi_agent import (
    ProcessAnalysisResult,
    PolicyRetrievalResult,
    ActionProposal,
    RiskAssessment,
    SpecialistOutputs,
    AgentTraceEvent,
    MultiAgentDiagnosisAnswer
)

def test_stage8_specialist_schemas_can_be_created():
    process_evidence = EvidenceItem(
        source_type = "event_log",
        source_name = "sample_log.csv",
        metric = "average_waiting_time",
        value = "Approve Order -> Ship Goods = 39h",
        interpretation = "This transition appears to be the main bottleneck."
    )

    policy_evidence = EvidenceItem(
        source_type = "process_documentation",
        source_name = "process_policy.md",
        metric = "shipment_sla",
        value = "Shipment should be prepared within 24-48 hours after approval.",
        interpretation = "Shipment delays should be checked against this SLA."
    )

    process_result = ProcessAnalysisResult(
        status = "completed",
        relevant_step = "shipment",
        bottleneck_transition= "Approve Order -> Ship Goods",
        waiting_time_summary= "The shipment transition has the highest average waiting time.",
        case_outliers= ["Case 3", "Case 7"],
        evidence = [process_evidence],
        confidence = "high"
    )

    policy_result = PolicyRetrievalResult(
        status = "completed",
        relevant_policy="Shipment Preparation",
        sla_threshold="24-48 hours after approval",
        delay_causes=["warehouse capacity", "missing shipment confirmation"],
        evidence=[policy_evidence],
        confidence="high",
    )

    action = ActionProposal(
        action_type="create_follow_up_task",
        action_description="Create a follow-up task for the warehouse team to check delayed shipments.",
        target_object="shipment",
        required_inputs=["case_id", "order_id", "current_shipment_status"],
        execution_mode="requires_human_approval",
        reason="The action may involve order-level operational data.",
    )

    risk = RiskAssessment(
        personal_data_involved=False,
        customer_or_order_data_exposed=True,
        permission_required=True,
        human_approval_required=True,
        audit_log_required=True,
        risk_level="medium",
        risk_flags=["order_data_exposed", "approval_required", "audit_log_required"],
        reason="The proposed action refers to order-level data and should be approved before execution.",
    )

    outputs = SpecialistOutputs(
        process_analysis=process_result,
        policy_retrieval=policy_result,
        action_proposal=action,
        risk_assessment=risk,
    )

    trace_event = AgentTraceEvent(
        trace_id="trace_test_001",
        agent_name="process_analyst_agent",
        activity="analyze_waiting_time",
        status="completed",
        input_summary="shipment delay question",
        output_summary="shipment transition identified as bottleneck",
        tools_used=["get_average_waiting_times"],
    )

    final_answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary="The shipment step appears delayed and should be checked against the shipment SLA.",
        process_finding=process_result.waiting_time_summary,
        policy_finding=policy_result.sla_threshold,
        proposed_action=action,
        risk_assessment=risk,
        recommended_next_check="Check the delayed shipment cases and confirm whether warehouse follow-up is needed.",
        confidence="high",
        execution_trace_id=trace_event.trace_id,
    )

    assert outputs.process_analysis.bottleneck_transition == "Approve Order -> Ship Goods"
    assert final_answer.proposed_action.execution_mode == "requires_human_approval"
    assert final_answer.risk_assessment.human_approval_required is True
    assert trace_event.tools_used == ["get_average_waiting_times"]
