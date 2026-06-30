"""Specialist-only agents plus the legacy SDK handoff comparison triage agent."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from agents import Agent

from pi_schemas.handoff import HandoffSpecialistAnswer

policy_handoff_agent = Agent(
    name="policy_handoff_agent",
    handoff_description=(
        "Use this agent when the user only wants the policy, SLA, SOP, "
        "or business rule perspectives."
    ),
    instructions=(
        "You are a governance and risk screening specialist. "
        "Do not make legal claims such as 'GDPR compliant' or 'GDPR violation'. "
        "Flag whether personal data, order/customer data, permission, human approval, "
        "or audit logging may be required. "
        "Return a structured HandoffSpecialistAnswer with specialist_type='risk'."
    ),
    output_type=HandoffSpecialistAnswer
)

risk_handoff_agent = Agent(
    name = "risk_handoff_agent",
    handoff_description=(
        "Use this agent when the user only wants compliance, approval, privacy, "
        "permission, or audit-risk screening."
    ),
    instructions=(
        "You are a governance and risk screening specialist. "
        "Do not make legal claims such as 'GDPR compliant' or 'GDPR violation'. "
        "Flag whether personal data, order/customer data, permission, human approval, "
        "or audit logging may be required. "
        "Return a structured HandoffSpecialistAnswer with specialist_type='risk'."
    ),
    output_type=HandoffSpecialistAnswer
)

action_handoff_agent = Agent(
    name = "action_handoff_agent",
    handoff_description= (
        "Use this agent when the user only wants an improvement action proposal, "
        "task proposal, ticket proposal, email draft idea, or action-flow idea."
    ),
    instructions=(
        "You are an improvement action planning specialist. "
        "You propose actions only; you must not claim that any action has been executed. "
        "For operational actions, state that human approval may be required. "
        "Return a structured HandoffSpecialistAnswer with specialist_type='action'."
    ),
    output_type=HandoffSpecialistAnswer
)

process_handoff_agent = Agent(
    name="process_handoff_agent",
    handoff_description=(
        "Use this agent when the user only wants process evidence such as KPI, "
        "variant comparison, waiting time, bottleneck, or case-level analysis."
    ),
    instructions=(
        "You are a process evidence specialist. "
        "You answer only from the process mining / event-log evidence perspective. "
        "Do not discuss policy or action execution. "
        "Return a structured HandoffSpecialistAnswer with specialist_type='process'."
    ),
    output_type=HandoffSpecialistAnswer
)


triage_handoff_agent = Agent(
    name="triage_handoff_agent",
    instructions = (
        "You are a triage agent for specialist-only process improvement requests. "
        "Your job is to decide whether the user is asking for only one specialist perspective. "
        "If the user asks only for policy/SLA/SOP/business rules, hand off to the Policy Handoff Agent. "
        "If the user asks only for compliance/risk/approval/audit/privacy screening, hand off to the Risk Handoff Agent. "
        "If the user asks only for action planning/task/ticket/email/action-flow proposal, hand off to the Action Planner Handoff Agent. "
        "If the user asks only for KPI, bottleneck, variant, waiting time, or event-log analysis, hand off to the Process Evidence Handoff Agent. "
        "If the user asks a broad diagnosis question requiring multiple specialists, do not hand off; explain that the main Process Improvement Agent flow should be used instead."
    ),
    handoffs = [
        policy_handoff_agent,
        risk_handoff_agent,
        action_handoff_agent,
        process_handoff_agent
    ]
)
