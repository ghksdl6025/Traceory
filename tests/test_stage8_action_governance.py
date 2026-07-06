from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from pi_schemas.multi_agent import (
    ActionProposal,
    MultiAgentDiagnosisAnswer,
    RiskAssessment,
)

from orchestration.action_governance import enforce_governance_and_consistency


def test_governance_changes_proposal_only_to_requires_human_approval():
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary="Test summary.",
        process_finding="Approve Order -> Ship Goods = 39.0h",
        policy_finding="Normal shipment timing is 24-48 hours.",
        proposed_action=ActionProposal(
            action_type="create_follow_up_task",
            action_description="Create follow-up task.",
            target_object="shipment",
            required_inputs=["shipment_id"],
            execution_mode="proposal_only",
            reason="Initial proposal.",
        ),
        risk_assessment=RiskAssessment(
            personal_data_involved=False,
            customer_or_order_data_exposed=True,
            permission_required=True,
            human_approval_required=True,
            audit_log_required=True,
            risk_level="medium",
            risk_flags=["human_approval_required"],
            reason="Order/shipment data may be exposed.",
        ),
        recommended_next_check="Check warehouse workload.",
        confidence="high",
        execution_trace_id="trace_test",
    )

    corrected = enforce_governance_and_consistency(answer)

    assert corrected.proposed_action.execution_mode == "requires_human_approval"
    assert corrected.risk_assessment.human_approval_required is True


def test_governance_corrects_basic_sla_wording_when_value_is_inside_range():
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=(
            "The likely bottleneck is Approve Order -> Ship Goods (39.0h), "
            "which is above the normal 24-48h shipment window."
        ),
        process_finding="Approve Order -> Ship Goods = 39.0h",
        policy_finding="Normal shipment timing is 24-48 hours.",
        proposed_action=None,
        risk_assessment=None,
        recommended_next_check="Check warehouse workload.",
        confidence="high",
        execution_trace_id="trace_test",
    )

    corrected = enforce_governance_and_consistency(answer)

    assert "above the normal 24-48h shipment window" not in corrected.summary
    assert "within the normal 24-48h shipment window" in corrected.summary


def test_governance_corrects_expected_window_wording_when_value_is_inside_range():
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=(
            "Approve Order -> Ship Goods has the highest average waiting time at 39.0h. "
            "Internal policy says shipment should normally occur within 24 to 48 hours "
            "after order approval, so this step is over the expected window."
        ),
        process_finding="Approve Order -> Ship Goods = 39.0h",
        policy_finding="Shipment should normally occur within 24 to 48 hours.",
        confidence="high",
        execution_trace_id="trace_test",
    )

    corrected = enforce_governance_and_consistency(answer)

    assert "over the expected window" not in corrected.summary
    assert "within the normal 24-48h shipment window" in corrected.summary


def test_governance_corrects_documented_target_wording_when_value_is_inside_range():
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=(
            "The likely bottleneck is Approve Order -> Ship Goods (39.0h average wait), "
            "which exceeds the documented 24–48 hour shipment target."
        ),
        process_finding="Approve Order -> Ship Goods = 39.0h",
        policy_finding="Shipment target is 24–48 hour after approval.",
        confidence="high",
        execution_trace_id="trace_test",
    )

    corrected = enforce_governance_and_consistency(answer)

    assert "exceeds the documented 24–48 hour shipment target" not in corrected.summary
    assert "within the normal 24-48h shipment window" in corrected.summary
