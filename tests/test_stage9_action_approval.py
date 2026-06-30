from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from pi_schemas.multi_agent import (
    ActionProposal,
    MultiAgentDiagnosisAnswer,
    RiskAssessment,
)
from orchestration.action_approval import (
    answer_requires_human_approval,
    create_approval_request,
    create_approval_request_from_parts,
    record_approval_decision,
    record_approval_decision_by_id,
    simulate_action_execution_by_approval_id,
    simulated_action_executions,
)


def make_answer():
    return MultiAgentDiagnosisAnswer(
        status="answered",
        summary="Shipment delay found.",
        process_finding="Approve Order -> Ship Goods has the highest waiting time.",
        policy_finding="Shipment should normally happen within 24-48 hours.",
        proposed_action=ActionProposal(
            action_type="create_follow_up_task",
            action_description="Create a follow-up task for delayed shipments.",
            target_object="delayed_shipment_cases",
            required_inputs=["shipment_id", "delay_reason"],
            execution_mode="requires_human_approval",
            reason="Operational follow-up requires approval.",
        ),
        risk_assessment=RiskAssessment(
            personal_data_involved=False,
            customer_or_order_data_exposed=True,
            permission_required=True,
            human_approval_required=True,
            audit_log_required=True,
            risk_level="medium",
            risk_flags=["approval_required"],
            reason="Order or shipment data may be exposed.",
        ),
        recommended_next_check="Check inventory and warehouse workload.",
        confidence="high",
        execution_trace_id="trace_test_001",
    )


def test_answer_requires_human_approval():
    answer = make_answer()

    assert answer_requires_human_approval(answer) is True


def test_create_approval_request_writes_pending_request(tmp_path):
    answer = make_answer()
    path = tmp_path / "action_approvals.jsonl"

    approval = create_approval_request(
        answer=answer,
        user_input="The shipment step seems delayed.",
        path=path,
    )

    assert approval.status == "pending"
    assert approval.trace_id == "trace_test_001"
    assert approval.action.action_type == "create_follow_up_task"
    assert path.exists()


def test_approved_action_can_be_simulated(tmp_path):
    answer = make_answer()
    approval_path = tmp_path / "action_approvals.jsonl"
    execution_path = tmp_path / "simulated_action_executions.jsonl"

    approval = create_approval_request(
        answer=answer,
        user_input="The shipment step seems delayed.",
        path=approval_path,
    )

    decided = record_approval_decision(
        approval=approval,
        approved=True,
        reason="Approved for test.",
        path=approval_path,
    )

    result = simulated_action_executions(
        approval=decided,
        path=execution_path,
    )

    assert result.status == "simulated_completed"
    assert result.real_execution_performed is False
    assert result.action_type == "create_follow_up_task"
    assert execution_path.exists()


def test_rejected_action_is_not_simulated_as_completed(tmp_path):
    answer = make_answer()
    approval_path = tmp_path / "action_approvals.jsonl"
    execution_path = tmp_path / "simulated_action_executions.jsonl"

    approval = create_approval_request(
        answer=answer,
        user_input="The shipment step seems delayed.",
        path=approval_path,
    )

    decided = record_approval_decision(
        approval=approval,
        approved=False,
        reason="Rejected for test.",
        path=approval_path,
    )

    result = simulated_action_executions(
        approval=decided,
        path=execution_path,
    )

    assert result.status == "rejected"
    assert result.real_execution_performed is False
    assert execution_path.exists()


def test_mcp_friendly_approval_helpers_return_stable_dicts(tmp_path):
    answer = make_answer()
    approval_path = tmp_path / "action_approvals.jsonl"
    execution_path = tmp_path / "simulated_action_executions.jsonl"

    approval = create_approval_request_from_parts(
        trace_id=answer.execution_trace_id,
        user_input="The shipment step seems delayed.",
        proposed_action=answer.proposed_action.model_dump(),
        risk_assessment=answer.risk_assessment.model_dump(),
        path=approval_path,
    )

    assert {
        "approval_id",
        "trace_id",
        "user_input",
        "action",
        "risk_assessment",
        "status",
        "created_at",
    } <= set(approval)
    assert approval["status"] == "pending"

    approved = record_approval_decision_by_id(
        approval_id=approval["approval_id"],
        approved=True,
        reason="Approved for test.",
        path=approval_path,
    )

    execution = simulate_action_execution_by_approval_id(
        approval_id=approval["approval_id"],
        approval_path=approval_path,
        execution_path=execution_path,
    )

    assert approved["status"] == "approved"
    assert {
        "execution_id",
        "approval_id",
        "trace_id",
        "action_type",
        "target_object",
        "status",
        "message",
        "executed_at",
        "real_execution_performed",
    } <= set(execution)
    assert execution["status"] == "simulated_completed"
    assert execution["real_execution_performed"] is False


def test_mcp_friendly_rejected_decision_blocks_simulation(tmp_path):
    answer = make_answer()
    approval_path = tmp_path / "action_approvals.jsonl"
    execution_path = tmp_path / "simulated_action_executions.jsonl"

    approval = create_approval_request_from_parts(
        trace_id=answer.execution_trace_id,
        user_input="The shipment step seems delayed.",
        proposed_action=answer.proposed_action.model_dump(),
        risk_assessment=answer.risk_assessment.model_dump(),
        path=approval_path,
    )
    rejected = record_approval_decision_by_id(
        approval_id=approval["approval_id"],
        approved=False,
        reason="Rejected for test.",
        path=approval_path,
    )
    execution = simulate_action_execution_by_approval_id(
        approval_id=approval["approval_id"],
        approval_path=approval_path,
        execution_path=execution_path,
    )

    assert rejected["status"] == "rejected"
    assert execution["status"] == "rejected"
    assert execution["real_execution_performed"] is False
