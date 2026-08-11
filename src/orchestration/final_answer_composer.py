from dataclasses import dataclass
import json

from agents import Runner

from orchestration.action_governance import (
    classify_action_governance,
    enforce_governance_and_consistency,
    missing_risk_block_notice,
)
from orchestration.final_answer_context import (
    FinalAnswerEvidenceContext,
    build_final_answer_prompt_payload,
)
from orchestration.grounding_validator import validate_grounded_claim_set
from pi_agents.multi_agent_agents import agent_for_model, grounded_claim_composer_agent
from pi_schemas.grounded_claims import (
    GroundedClaim,
    GroundedClaimSet,
    GroundingFailureCode,
    GroundingResolutionMode,
    GroundingValidationResult,
)
from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer, SupervisorNextStep


MAX_GROUNDED_CLAIMS = 12


@dataclass(frozen=True)
class GroundedFinalAnswerComposition:
    claim_set: GroundedClaimSet
    validation: GroundingValidationResult
    final_answer: MultiAgentDiagnosisAnswer


class GroundedClaimCompositionError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        failure_code: GroundingFailureCode,
        claim_set: GroundedClaimSet | None = None,
        validation: GroundingValidationResult | None = None,
    ) -> None:
        super().__init__(message)
        self.failure_code = failure_code
        self.claim_set = claim_set
        self.validation = validation


@dataclass(frozen=True)
class GroundedFinalAnswerResolution:
    mode: GroundingResolutionMode
    final_answer: MultiAgentDiagnosisAnswer
    claim_set: GroundedClaimSet
    validation: GroundingValidationResult
    failure_code: GroundingFailureCode | None = None
    generated_claim_count: int = 0
    accepted_claim_count: int = 0
    rejected_claim_count: int = 0
    grounding_issue_count: int = 0
    composer_agent_call_count: int = 1


def build_grounded_claim_prompt(context: FinalAnswerEvidenceContext) -> str:
    payload = build_final_answer_prompt_payload(context)
    language_style = (
        "Write the claim text for a non-technical operations owner in plain German. "
        "Use Vorgang/Vorgänge instead of Fall/Fälle or case, Arbeitsdatei instead of Upload-Log or event log, "
        "describe waits as 'zwischen Schritt X und Schritt Y' instead of Transition or Übergang, "
        "use größte Verzögerung instead of Bottleneck, Webquellen instead of Web Evidence, and Zeile instead of row. "
        "Keep filenames, original column names, and recorded activity values unchanged and identify them as source values. "
        if context.response_language == "German"
        else "Write the claim text in plain English for a non-technical operations owner. "
    )
    return (
        "Compose concise grounded claims from the bounded evidence context. Return "
        "GroundedClaimSet only. Every non-limitation claim must cite only evidence IDs "
        "shown in evidence_catalog. Limitation claims must use scope='none' and "
        "evidence_ids=[]. Keep facts, inferences, recommendations, and limitations distinct. "
        "external_web evidence provides general context only and is not event-log proof. "
        "Process Story evidence is made of server-resolved selected observations; an observed "
        "fact does not prove an unrecorded cause. Use source_type to distinguish factual source "
        "categories; RuntimeEvidenceOrigin does not replace source_type. Story lead inference, "
        "business context, priority reason, and suggested actions are not factual proof. "
        "Do not add unsupported numbers, treat external context as current-process proof, "
        "or claim any production action or Tool Proposal implementation occurred. Use no more "
        "than 12 claims. Any example evidence ID is a placeholder, not an ID to copy. "
        f"{language_style}\n\n"
        "Evidence context JSON:\n"
        f"{json.dumps(payload, indent=2)}"
    )


def build_final_answer_prompt(context: FinalAnswerEvidenceContext) -> str:
    """Compatibility wrapper for the canonical grounded-claim prompt."""
    return build_grounded_claim_prompt(context)


async def compose_grounded_claims_from_context(
    context: FinalAnswerEvidenceContext,
    model: str | None = None,
) -> GroundedClaimSet:
    prompt = build_grounded_claim_prompt(context)
    try:
        result = await Runner.run(
            agent_for_model(grounded_claim_composer_agent, model),
            prompt,
        )
    except Exception as exc:
        raise GroundedClaimCompositionError(
            "Grounded claim composition could not be completed.",
            failure_code="provider_failure",
        ) from exc
    try:
        claim_set = (
            result.final_output
            if isinstance(result.final_output, GroundedClaimSet)
            else GroundedClaimSet.model_validate(result.final_output)
        )
    except Exception as exc:
        raise GroundedClaimCompositionError(
            "Grounded claim composition returned an invalid structured result.",
            failure_code="structured_output_invalid",
        ) from exc
    if not claim_set.claims:
        raise GroundedClaimCompositionError(
            "Grounded claim composition returned no claims.",
            failure_code="empty_claim_set",
            claim_set=claim_set,
        )
    if len(claim_set.claims) > MAX_GROUNDED_CLAIMS:
        raise GroundedClaimCompositionError(
            "Grounded claim composition exceeded the claim count limit.",
            failure_code="claim_limit_exceeded",
            claim_set=claim_set,
        )
    return claim_set


def render_grounded_claims_to_answer(
    *,
    context: FinalAnswerEvidenceContext,
    claim_set: GroundedClaimSet,
) -> MultiAgentDiagnosisAnswer:
    if not claim_set.claims:
        raise GroundedClaimCompositionError(
            "Grounded claim composition returned no claims.",
            failure_code="empty_claim_set",
            claim_set=claim_set,
        )
    initial = context.initial_answer
    summary = _bullets([claim.text for claim in claim_set.claims])
    process_finding = _optional_bullets(
        [
            claim.text
            for claim in claim_set.claims
            if claim.kind in {"fact", "inference"}
            and claim.scope in {"current_process", "user_confirmation"}
        ]
    )
    policy_finding = _optional_bullets(
        [
            claim.text
            for claim in claim_set.claims
            if claim.kind in {"fact", "inference"}
            and claim.scope in {"documented_policy", "external_context"}
        ]
    )
    recommendations = [
        claim.text for claim in claim_set.claims if claim.kind == "recommendation"
    ]
    limitations = [
        claim.text for claim in claim_set.claims if claim.kind == "limitation"
    ]
    missing_items = (
        limitations
        if context.ready_for_final_answer
        else _deduplicate([*initial.missing_items, *limitations])
    )
    answer = MultiAgentDiagnosisAnswer(
        status=initial.status,
        summary=summary,
        process_finding=process_finding,
        policy_finding=policy_finding,
        proposed_action=initial.proposed_action,
        risk_assessment=initial.risk_assessment,
        recommended_next_check=_optional_bullets(recommendations),
        confidence=initial.confidence,
        execution_trace_id=initial.execution_trace_id,
        next_step=initial.next_step,
        final_answer_ready=initial.final_answer_ready,
        missing_items=missing_items,
        specialist_outputs=initial.specialist_outputs,
        analysis_plan=initial.analysis_plan,
        evidence_context=initial.evidence_context,
    )
    answer = enforce_governance_and_consistency(answer)
    return _apply_control_state(answer, initial=initial, context=context)


async def compose_grounded_final_answer_from_context(
    context: FinalAnswerEvidenceContext,
    model: str | None = None,
) -> GroundedFinalAnswerComposition:
    claim_set = await compose_grounded_claims_from_context(context, model=model)
    validation = validate_grounded_claim_set(
        claim_set=claim_set,
        evidence_catalog=context.evidence_catalog,
    )
    if not validation.is_valid:
        raise GroundedClaimCompositionError(
            "Grounded claim composition failed deterministic validation.",
            failure_code="validation_failed",
            claim_set=claim_set,
            validation=validation,
        )
    final_answer = render_grounded_claims_to_answer(
        context=context,
        claim_set=claim_set,
    )
    return GroundedFinalAnswerComposition(
        claim_set=claim_set,
        validation=validation,
        final_answer=final_answer,
    )


async def compose_final_answer_from_context(
    context: FinalAnswerEvidenceContext,
    model: str | None = None,
) -> MultiAgentDiagnosisAnswer:
    composition = await compose_grounded_final_answer_from_context(context, model=model)
    return composition.final_answer


async def resolve_grounded_final_answer_from_context(
    context: FinalAnswerEvidenceContext,
    model: str | None = None,
) -> GroundedFinalAnswerResolution:
    try:
        composition = await compose_grounded_final_answer_from_context(
            context,
            model=model,
        )
    except GroundedClaimCompositionError as error:
        if (
            error.failure_code == "validation_failed"
            and error.claim_set is not None
            and error.validation is not None
        ):
            return build_grounded_degradation(context=context, error=error)
        return _insufficient_resolution(context=context, error=error)
    if not any(
        claim.kind in {"fact", "inference", "recommendation"}
        for claim in composition.claim_set.claims
    ):
        return _insufficient_resolution(
            context=context,
            error=GroundedClaimCompositionError(
                "Grounded claim composition returned no substantive claims.",
                failure_code="no_substantive_claims",
                claim_set=composition.claim_set,
                validation=composition.validation,
            ),
        )
    claim_count = len(composition.claim_set.claims)
    return GroundedFinalAnswerResolution(
        mode="grounded",
        final_answer=composition.final_answer,
        claim_set=composition.claim_set,
        validation=composition.validation,
        generated_claim_count=claim_count,
        accepted_claim_count=claim_count,
    )


def build_grounded_degradation(
    *,
    context: FinalAnswerEvidenceContext,
    error: GroundedClaimCompositionError,
) -> GroundedFinalAnswerResolution:
    original = error.claim_set
    original_validation = error.validation
    if original is None or original_validation is None:
        return _insufficient_resolution(context=context, error=error)
    accepted_ids = set(original_validation.accepted_claim_ids)
    accepted = [claim for claim in original.claims if claim.claim_id in accepted_ids]
    if not any(claim.kind in {"fact", "inference", "recommendation"} for claim in accepted):
        return _insufficient_resolution(context=context, error=error)
    limitation = _fallback_limitation(
        existing_ids={claim.claim_id for claim in accepted},
        language=context.response_language,
        degraded=True,
    )
    safe_claim_set = GroundedClaimSet(claims=[*accepted, limitation])
    safe_validation = validate_grounded_claim_set(
        claim_set=safe_claim_set,
        evidence_catalog=context.evidence_catalog,
    )
    if not safe_validation.is_valid:
        return _insufficient_resolution(context=context, error=error)
    return GroundedFinalAnswerResolution(
        mode="degraded",
        final_answer=render_grounded_claims_to_answer(
            context=context,
            claim_set=safe_claim_set,
        ),
        claim_set=safe_claim_set,
        validation=safe_validation,
        failure_code="validation_failed",
        generated_claim_count=len(original.claims),
        accepted_claim_count=len(original_validation.accepted_claim_ids),
        rejected_claim_count=len(original_validation.rejected_claim_ids),
        grounding_issue_count=len(original_validation.issues),
    )


def _insufficient_resolution(
    *,
    context: FinalAnswerEvidenceContext,
    error: GroundedClaimCompositionError,
) -> GroundedFinalAnswerResolution:
    claim_set = GroundedClaimSet(
        claims=[
            _fallback_limitation(
                existing_ids=set(),
                language=context.response_language,
                degraded=False,
            )
        ]
    )
    validation = validate_grounded_claim_set(
        claim_set=claim_set,
        evidence_catalog=context.evidence_catalog,
    )
    if not validation.is_valid:
        raise RuntimeError("Deterministic grounding fallback validation failed.")
    original_validation = error.validation
    return GroundedFinalAnswerResolution(
        mode="insufficient_evidence",
        final_answer=render_grounded_claims_to_answer(
            context=context,
            claim_set=claim_set,
        ),
        claim_set=claim_set,
        validation=validation,
        failure_code=error.failure_code,
        generated_claim_count=len(error.claim_set.claims) if error.claim_set else 0,
        accepted_claim_count=(
            len(original_validation.accepted_claim_ids) if original_validation else 0
        ),
        rejected_claim_count=(
            len(original_validation.rejected_claim_ids) if original_validation else 0
        ),
        grounding_issue_count=len(original_validation.issues) if original_validation else 0,
    )


def _fallback_limitation(
    *,
    existing_ids: set[str],
    language: str,
    degraded: bool,
) -> GroundedClaim:
    base_id = "grounding-fallback-limitation"
    claim_id = base_id
    suffix = 2
    while claim_id in existing_ids:
        claim_id = f"{base_id}-{suffix}"
        suffix += 1
    if degraded:
        text = (
            "Einige erzeugte Aussagen wurden ausgelassen, weil sie nicht anhand der "
            "verfügbaren Nachweise bestätigt werden konnten."
            if language == "German"
            else "Some generated claims were omitted because they could not be verified "
            "against the available evidence."
        )
    else:
        text = (
            "Traceory konnte aus den verfügbaren Nachweisen keine vollständig belegte "
            "Antwort erstellen."
            if language == "German"
            else "Traceory could not produce a fully grounded answer from the available evidence."
        )
    return GroundedClaim(
        claim_id=claim_id,
        kind="limitation",
        scope="none",
        text=text,
        evidence_ids=[],
    )


def _apply_control_state(
    answer: MultiAgentDiagnosisAnswer,
    *,
    initial: MultiAgentDiagnosisAnswer,
    context: FinalAnswerEvidenceContext,
) -> MultiAgentDiagnosisAnswer:
    if answer.status == "blocked_by_risk":
        notice = missing_risk_block_notice()
        summary = answer.summary.rstrip()
        if notice not in summary:
            summary = f"{summary}\n\n{notice}"
        return answer.model_copy(
            update={
                "summary": summary,
                "next_step": SupervisorNextStep.ANSWER_NOW,
                "final_answer_ready": True,
                "missing_items": _deduplicate(
                    [*initial.missing_items, *answer.missing_items]
                ),
            }
        )
    if initial.status in {
        "approval_pending",
        "approval_rejected",
        "answered_after_approval",
    }:
        return answer.model_copy(
            update={
                "status": initial.status,
                "next_step": initial.next_step,
                "final_answer_ready": initial.final_answer_ready,
            }
        )
    if classify_action_governance(answer) == "approval_required":
        return answer.model_copy(
            update={
                "status": "approval_required",
                "next_step": SupervisorNextStep.REQUEST_HUMAN_APPROVAL,
                "final_answer_ready": False,
            }
        )
    if context.ready_for_final_answer and initial.status in {
        "needs_web_evidence",
        "needs_tool_proposal",
    }:
        return answer.model_copy(
            update={
                "status": "answered",
                "next_step": SupervisorNextStep.ANSWER_NOW,
                "final_answer_ready": True,
            }
        )
    return answer


def _bullets(values: list[str]) -> str:
    return "\n".join(f"- {value}" for value in values)


def _optional_bullets(values: list[str]) -> str | None:
    if not values:
        return None
    return values[0] if len(values) == 1 else _bullets(values)


def _deduplicate(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
