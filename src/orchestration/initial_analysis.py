from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from orchestration.action_governance import (
    classify_action_governance,
    enforce_governance_and_consistency,
    suppress_unrequested_action,
)
from orchestration.agentic_supervisor_runner import run_agentic_supervisor
from orchestration.analysis_planner import run_analysis_planner
from orchestration.evidence_collector import collect_evidence
from orchestration.evidence_policy import EvidencePolicy
from orchestration.runtime_evidence_normalizer import build_runtime_evidence_catalog
from orchestration.runtime_event_log import (
    RuntimeEventLogger,
    RuntimeTraceEvent,
)
from orchestration.tool_planner import ToolPlan
from orchestration.trace_logger import to_jsonable
from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer, SupervisorNextStep
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog


@dataclass(frozen=True)
class InitialAnalysisResult:
    trace_id: str
    raw_user_question: str
    evidence_policy: EvidencePolicy
    analysis_plan: ToolPlan
    collected_evidence: dict[str, Any]
    evidence_catalog: RuntimeEvidenceCatalog
    normalized_answer: MultiAgentDiagnosisAnswer
    trace_events: tuple[RuntimeTraceEvent, ...]
    planning_status: str
    evidence_status: str
    tool_call_count: int

    def compatibility_dict(self) -> dict[str, Any]:
        return {
            "mode": "main_process_improvement",
            "trace_id": self.trace_id,
            "question": self.raw_user_question,
            "deterministic_state": {
                "trace_id": self.trace_id,
                "evidence_policy": to_jsonable(self.evidence_policy),
                "tool_plan": to_jsonable(self.analysis_plan),
                "collected_evidence": to_jsonable(self.collected_evidence),
                "evidence_catalog": self.evidence_catalog.model_dump(mode="json"),
                "trace_events": [
                    event.model_dump(mode="json") for event in self.trace_events
                ],
            },
            "agentic_answer": self.normalized_answer.model_dump(mode="json"),
        }


def ensure_initial_analysis_result(
    value: InitialAnalysisResult | dict[str, Any],
    *,
    raw_user_question: str,
) -> InitialAnalysisResult:
    if isinstance(value, InitialAnalysisResult):
        return value
    if not isinstance(value, dict) or "agentic_answer" not in value:
        raise ValueError("Initial analysis did not contain a normalized answer.")
    deterministic = value.get("deterministic_state") or {}
    answer = _normalize_initial_answer(
        MultiAgentDiagnosisAnswer.model_validate(value["agentic_answer"]),
        raw_user_question=raw_user_question,
    )
    catalog = RuntimeEvidenceCatalog.model_validate(
        deterministic.get("evidence_catalog") or {}
    )
    collected = deterministic.get("collected_evidence") or {}
    return InitialAnalysisResult(
        trace_id=str(value.get("trace_id") or answer.execution_trace_id),
        raw_user_question=raw_user_question,
        evidence_policy=EvidencePolicy(
            False, False, False, False, False, "Compatibility test result."
        ),
        analysis_plan=ToolPlan(),
        collected_evidence=collected,
        evidence_catalog=catalog,
        normalized_answer=answer,
        trace_events=(),
        planning_status="unknown",
        evidence_status="unknown",
        tool_call_count=len(collected.get("tool_calls", [])),
    )


async def run_initial_analysis(
    *,
    agent_prompt_context: str,
    raw_user_question: str,
    event_log_path: str | None = None,
    documentation_path: str | None = None,
    analysis_context: dict[str, Any] | None = None,
    model: str | None = None,
    runtime_logger: RuntimeEventLogger | None = None,
    parent_event_id: str | None = None,
) -> InitialAnalysisResult:
    logger = runtime_logger or RuntimeEventLogger()
    first_event = len(logger.events)
    initial_started = logger.started(
        "Initial analysis started",
        parent_event_id=parent_event_id,
        actor="runtime",
    )

    evidence_policy, analysis_plan = await run_analysis_planner(
        user_input=agent_prompt_context,
        analysis_context=analysis_context,
        model=model,
    )
    planned_step_count = len(analysis_plan.steps)
    logger.completed(
        "Planning completed",
        parent_event_id=initial_started.event_id,
        actor="analysis_planner",
        metadata={
            "plan_status": "planned" if planned_step_count else "empty",
            "planned_step_count": planned_step_count,
        },
    )

    evidence_started = logger.started(
        "Evidence collection started",
        parent_event_id=initial_started.event_id,
        actor="evidence_collector",
    )
    collected_evidence = await collect_evidence(
        user_input=agent_prompt_context,
        policy=evidence_policy,
        tool_plan=analysis_plan,
        event_log_path=event_log_path,
        documentation_path=documentation_path,
    )
    tool_calls = list(collected_evidence.get("tool_calls", []))
    evidence_status = (
        collected_evidence.get("analysis_plan", {}).get("status")
        or ("completed" if tool_calls else "empty")
    )
    logger.completed(
        "Evidence collection completed",
        parent_event_id=evidence_started.event_id,
        actor="evidence_collector",
        metadata={
            "plan_status": evidence_status,
            "planned_step_count": planned_step_count,
            "tool_call_count": len(tool_calls),
        },
    )

    evidence_catalog = build_runtime_evidence_catalog(
        collected_evidence=collected_evidence,
        analysis_context=analysis_context,
    )
    if evidence_status == "unavailable":
        logger.skipped(
            "Supervisor skipped",
            parent_event_id=initial_started.event_id,
            agent_name="supervisor_agent",
            output_summary="Process evidence unavailable; returning verified local evidence only.",
        )
        answer = MultiAgentDiagnosisAnswer(
            status="needs_clarification",
            summary="Process evidence collection was unavailable.",
            confidence="low",
            execution_trace_id=logger.trace_id,
            next_step=SupervisorNextStep.STOP_LOW_CONFIDENCE,
            final_answer_ready=False,
            missing_items=["process-analysis service evidence"],
            analysis_plan={"route": "mcp_unavailable"},
        )
    else:
        supervisor_started = logger.started(
            "Supervisor started",
            parent_event_id=initial_started.event_id,
            agent_name="supervisor_agent",
        )
        answer = await run_agentic_supervisor(
            user_input=agent_prompt_context,
            evidence_policy=evidence_policy,
            tool_plan=analysis_plan,
            collected_evidence=collected_evidence,
            model=model,
            trace_id=logger.trace_id,
            analysis_context=analysis_context,
        )
        logger.completed(
            "Supervisor completed",
            parent_event_id=supervisor_started.event_id,
            agent_name="supervisor_agent",
            output_summary=f"status={answer.status}; next_step={_next_step(answer).value}",
        )
    answer = _normalize_initial_answer(
        answer,
        raw_user_question=raw_user_question,
    )
    logger.completed(
        "Initial analysis completed",
        parent_event_id=initial_started.event_id,
        metadata={
            "plan_status": "planned" if planned_step_count else "empty",
            "planned_step_count": planned_step_count,
            "tool_call_count": len(tool_calls),
            "evidence_record_count": len(evidence_catalog.records),
        },
    )

    return InitialAnalysisResult(
        trace_id=logger.trace_id,
        raw_user_question=raw_user_question,
        evidence_policy=evidence_policy,
        analysis_plan=analysis_plan,
        collected_evidence=collected_evidence,
        evidence_catalog=evidence_catalog,
        normalized_answer=answer,
        trace_events=tuple(logger.events[first_event:]),
        planning_status="planned" if planned_step_count else "empty",
        evidence_status=evidence_status,
        tool_call_count=len(tool_calls),
    )


def _normalize_initial_answer(
    answer: MultiAgentDiagnosisAnswer,
    *,
    raw_user_question: str,
) -> MultiAgentDiagnosisAnswer:
    return normalize_followup_contract(
        enforce_governance_and_consistency(
            suppress_unrequested_action(
                answer,
                raw_user_question=raw_user_question,
            )
        )
    )


def normalize_followup_contract(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    policy = answer.specialist_outputs.policy_retrieval
    process = answer.specialist_outputs.process_analysis
    needs_web = (
        answer.status == "needs_web_evidence"
        or (policy is not None and policy.web_evidence_request.needs_web_evidence)
        or (
            not answer.final_answer_ready
            and any(
                _missing_item_requests_external_evidence(item)
                for item in answer.missing_items
            )
        )
    )
    needs_tool_proposal = process is not None and (
        process.status == "needs_new_tool"
        or (
            process.tool_gap.is_tool_gap
            and process.tool_gap.proposed_tool_draft is not None
        )
    )
    if needs_web and _next_step(answer) != SupervisorNextStep.REQUEST_WEB_EVIDENCE:
        return answer.model_copy(
            update={
                "status": "needs_web_evidence",
                "next_step": SupervisorNextStep.REQUEST_WEB_EVIDENCE,
                "final_answer_ready": False,
                "missing_items": answer.missing_items or ["external web evidence"],
            }
        )
    if (
        needs_tool_proposal
        and _next_step(answer) != SupervisorNextStep.STORE_TOOL_PROPOSAL
    ):
        return answer.model_copy(
            update={
                "status": "needs_tool_proposal",
                "next_step": SupervisorNextStep.STORE_TOOL_PROPOSAL,
                "final_answer_ready": False,
                "missing_items": answer.missing_items
                or ["missing process-analysis capability"],
            }
        )
    if (
        _next_step(answer) == SupervisorNextStep.STORE_TOOL_PROPOSAL
        and not needs_tool_proposal
        and answer.status != "needs_tool_proposal"
    ):
        return answer.model_copy(
            update={
                "status": "answered",
                "next_step": SupervisorNextStep.ANSWER_NOW,
                "final_answer_ready": True,
            }
        )
    if (
        classify_action_governance(answer) == "approval_required"
        and _next_step(answer) != SupervisorNextStep.REQUEST_HUMAN_APPROVAL
    ):
        return answer.model_copy(
            update={
                "status": "approval_required",
                "next_step": SupervisorNextStep.REQUEST_HUMAN_APPROVAL,
                "final_answer_ready": False,
            }
        )
    return answer


def _next_step(answer: MultiAgentDiagnosisAnswer) -> SupervisorNextStep:
    if isinstance(answer.next_step, SupervisorNextStep):
        return answer.next_step
    return SupervisorNextStep(answer.next_step)


def _missing_item_requests_external_evidence(item: str) -> bool:
    item_lower = item.lower()
    return "external" in item_lower or "web evidence" in item_lower
