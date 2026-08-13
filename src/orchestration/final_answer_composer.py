from dataclasses import dataclass
import json
import re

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
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog, RuntimeEvidenceRecord
from process_app.services.question_intent import (
    asks_cause,
    asks_internal_policy,
    asks_policy_compliance,
)


MAX_GROUNDED_CLAIMS = 12
_INTERNAL_OUTPUT_TERMS = re.compile(
    r"\b(?:process_story|grounding|indistinguishable_attribute_groups|runtime|agent)\b"
    r"|\bevidence catalog\b",
    re.IGNORECASE,
)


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
        "Answer the user's question directly. Put the direct answer first, or state plainly "
        "when the evidence cannot answer it. Do not substitute nearby policy context for a "
        "cause. For a why question, do not claim causality unless the evidence supports it. "
        "For a question like 'Why are these affected?', first explain why the selected items "
        "meet the active Process Story finding; this selection rule is not the same as root cause. "
        "Prefer three to five claims ordered as answer, supporting evidence, limitation, and "
        "next check; omit categories that add no useful information. "
        "Never mention internal names such as process_story, evidence catalog, grounding, "
        "indistinguishable_attribute_groups, agent, tool, or runtime. Say source rows, recorded "
        "cases, attributes that overlap completely, or attached policy instead. "
        "Do not repeat a segment or attribute from the user's question unless it appears in "
        "the cited evidence. Compare affected and other recorded rows before describing a "
        "concentration. If two attributes have the same split, say they cannot be separated. "
        "When terminal_outcome_segments lists indistinguishable_attribute_groups, the answer "
        "must explicitly say those attributes cannot be separated with this data and must not "
        "present either attribute as the cause. "
        "When it lists attributes_with_no_outcome_difference, explicitly state that the recorded "
        "outcome rate does not differ across that attribute's values. For a question blaming a "
        "person, lead with this counterevidence and do not suggest individual fault. "
        "Never say all, every, always, or none unless the cited evidence covers the full "
        "population and supports that absolute statement. Claim text must not begin with "
        "labels such as Supporting evidence, Limitation, or Next check because the renderer "
        "adds those labels. A next check may gather missing evidence but must not claim an "
        "unverified policy or action will improve the result. "
        "Use an inference claim only for a plausible explanation; if the evidence supports no "
        "cause, omit inference and state the uncertainty as a limitation. "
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
    _validate_claim_presentation(claim_set)
    if asks_cause(context.question):
        if not any(claim.kind == "limitation" for claim in claim_set.claims):
            raise GroundedClaimCompositionError(
                "A causal answer must state what remains uncertain.",
                failure_code="structured_output_invalid",
                claim_set=claim_set,
            )
        if not any(claim.kind == "recommendation" for claim in claim_set.claims):
            raise GroundedClaimCompositionError(
                "A causal answer must include one evidence-backed next check.",
                failure_code="structured_output_invalid",
                claim_set=claim_set,
            )
    return claim_set


def _validate_claim_presentation(claim_set: GroundedClaimSet) -> None:
    normalized: set[str] = set()
    for claim in claim_set.claims:
        text = re.sub(r"\s+", " ", claim.text).strip()
        key = re.sub(r"[^\w]+", " ", text.casefold()).strip()
        if key in normalized or _INTERNAL_OUTPUT_TERMS.search(text):
            raise GroundedClaimCompositionError(
                "Grounded claim composition did not meet the user-facing output contract.",
                failure_code="structured_output_invalid",
                claim_set=claim_set,
            )
        normalized.add(key)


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
    visible_claims = _claims_relevant_to_question(
        context.question or "",
        claim_set.claims,
    )
    summary = _bullets(
        [
            f"{_claim_section_label(claim, context.response_language)}: {_clean_claim_text(claim)}"
            for claim in _summary_claims(visible_claims)
        ]
    )
    source_links = _external_source_links(context, claim_set)
    if source_links:
        summary += "\n\n" + ("Quellen: " if context.response_language == "German" else "Sources: ") + ", ".join(source_links)
    process_finding = _optional_bullets(
        [
            _clean_claim_text(claim)
            for claim in visible_claims
            if claim.kind in {"fact", "inference"}
            and claim.scope in {"current_process", "user_confirmation"}
        ]
    )
    policy_finding = _optional_bullets(
        [
            _clean_claim_text(claim)
            for claim in visible_claims
            if claim.kind in {"fact", "inference"}
            and claim.scope in {"documented_policy", "external_context"}
        ]
    )
    recommendations = [
        _clean_claim_text(claim) for claim in visible_claims if claim.kind == "recommendation"
    ]
    limitations = [
        claim.text for claim in visible_claims if claim.kind == "limitation"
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
    selected_finding_fact = _selected_finding_fallback_claim(
        context=context,
        existing_ids={claim.claim_id for claim in accepted},
    )
    if selected_finding_fact is not None:
        accepted.insert(0, selected_finding_fact)
    if not any(claim.kind in {"fact", "inference", "recommendation"} for claim in accepted):
        accepted.extend(
            _deterministic_evidence_fallback_claims(
                context=context,
                existing_ids={claim.claim_id for claim in accepted},
            )
        )
    if asks_cause(context.question) and not any(
        claim.kind == "recommendation" for claim in accepted
    ):
        next_check = _selected_finding_next_check_claim(
            context=context,
            existing_ids={claim.claim_id for claim in accepted},
        )
        if next_check is not None:
            accepted.append(next_check)
    if not any(claim.kind in {"fact", "inference", "recommendation"} for claim in accepted):
        return _insufficient_resolution(context=context, error=error)
    limitation = _fallback_limitation(
        existing_ids={claim.claim_id for claim in accepted},
        language=context.response_language,
        degraded=True,
        question=context.question,
        evidence_catalog=context.evidence_catalog,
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
    preferred_origins: tuple[str, ...] = (),
) -> GroundedFinalAnswerResolution:
    selected_finding_fact = _selected_finding_fallback_claim(
        context=context,
        existing_ids=set(),
    )
    existing_ids = (
        {selected_finding_fact.claim_id} if selected_finding_fact is not None else set()
    )
    evidence_facts = _deterministic_evidence_fallback_claims(
        context=context,
        existing_ids=existing_ids,
        preferred_origins=preferred_origins,
        excluded_evidence_ids=(
            set(selected_finding_fact.evidence_ids)
            if selected_finding_fact is not None
            else set()
        ),
    )
    existing_ids.update(claim.claim_id for claim in evidence_facts)
    next_check = (
        _selected_finding_next_check_claim(context=context, existing_ids=existing_ids)
        if asks_cause(context.question)
        else None
    )
    if next_check is not None:
        existing_ids.add(next_check.claim_id)
    claim_set = GroundedClaimSet(
        claims=[
            *([selected_finding_fact] if selected_finding_fact is not None else []),
            *evidence_facts,
            *([next_check] if next_check is not None else []),
            _fallback_limitation(
                existing_ids=existing_ids,
                language=context.response_language,
                degraded=False,
                question=context.question,
                evidence_catalog=context.evidence_catalog,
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


def build_evidence_only_resolution(
    context: FinalAnswerEvidenceContext,
) -> GroundedFinalAnswerResolution:
    """Render verified evidence without an LLM when the source already contains usable prose."""
    resolution = _insufficient_resolution(
        context=context,
        error=GroundedClaimCompositionError(
            "Evidence-only rendering requested.",
            failure_code="provider_failure",
        ),
        preferred_origins=("external_web",),
    )
    substantive = any(claim.kind != "limitation" for claim in resolution.claim_set.claims)
    if not substantive:
        return resolution
    return GroundedFinalAnswerResolution(
        mode="grounded",
        final_answer=resolution.final_answer,
        claim_set=resolution.claim_set,
        validation=resolution.validation,
        generated_claim_count=0,
        accepted_claim_count=len(resolution.validation.accepted_claim_ids),
        composer_agent_call_count=0,
    )


def _fallback_limitation(
    *,
    existing_ids: set[str],
    language: str,
    degraded: bool,
    evidence_catalog: RuntimeEvidenceCatalog,
    question: str | None = None,
) -> GroundedClaim:
    base_id = "grounding-fallback-limitation"
    claim_id = base_id
    suffix = 2
    while claim_id in existing_ids:
        claim_id = f"{base_id}-{suffix}"
        suffix += 1
    asks_for_cause = bool(question and asks_cause(question))
    missing_internal_policy = bool(
        question
        and asks_internal_policy(question)
        and not any(
            record.origin == "process_documentation"
            for record in evidence_catalog.records
        )
    )
    if missing_internal_policy:
        text = (
            "Für den ausgewählten Vorgang ist keine passende interne Richtlinie beigefügt. "
            "Eine öffentliche Webquelle kann die interne Regel nicht ersetzen."
            if language == "German"
            else "No matching internal policy is attached to the selected log. A public web "
            "source cannot replace the organization's internal rule."
        )
    elif any(
        record.origin == "external_web" for record in evidence_catalog.records
    ):
        text = (
            "Diese Quellen bieten externe Orientierung; sie belegen nicht, was in dieser "
            "Arbeitsdatei passiert ist oder warum."
            if language == "German"
            else "These sources provide external guidance; they do not prove what happened "
            "in this log or why."
        )
    elif asks_for_cause:
        text = (
            "Traceory konnte keine vollständige Erklärung der Ursache belegen. Es werden "
            "nur belegte Aussagen angezeigt."
            if language == "German"
            else "Traceory could not verify a complete explanation of the cause. Only "
            "supported statements are shown."
        )
    elif degraded:
        text = (
            "Traceory konnte nur einen Teil der Antwort belegen. Nicht belegte Aussagen "
            "wurden weggelassen."
            if language == "German"
            else "Traceory could verify only part of the answer. Unsupported statements "
            "were left out."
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


def _claim_section_label(claim: GroundedClaim, language: str) -> str:
    german = language == "German"
    if claim.kind == "limitation":
        return "Was noch unklar ist" if german else "What remains uncertain"
    if claim.kind == "recommendation":
        return "Als Nächstes prüfen" if german else "Check next"
    if claim.scope == "external_context":
        return "Externe Orientierung" if german else "External context"
    if claim.scope == "documented_policy":
        return "Dokumentierte Vorgabe" if german else "Documented rule"
    if claim.kind == "inference":
        return "Mögliche Erklärung" if german else "Possible explanation"
    return "Was die Daten zeigen" if german else "What the data shows"


def _clean_claim_text(claim: GroundedClaim) -> str:
    prefixes = (
        "supporting evidence:", "evidence:", "what the data shows:",
        "possible explanation:", "inference:", "next check:", "check next:",
        "recommendation:", "limitation:", "limitations:", "what remains uncertain:",
    )
    text = claim.text.strip()
    text = text.replace(
        "indistinguishable_attribute_groups",
        "the recorded attributes overlap completely",
    )
    lowered = text.casefold()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            return text[len(prefix):].lstrip()
    return text


def _external_source_links(
    context: FinalAnswerEvidenceContext,
    claim_set: GroundedClaimSet,
) -> list[str]:
    cited = {
        evidence_id
        for claim in claim_set.claims
        if claim.scope == "external_context"
        for evidence_id in claim.evidence_ids
    }
    links = []
    for record in context.evidence_catalog.records:
        if record.reference.evidence_id not in cited or record.origin != "external_web":
            continue
        payload = record.payload if isinstance(record.payload, dict) else {}
        title, url = payload.get("title"), payload.get("url")
        if isinstance(title, str) and isinstance(url, str) and url.startswith(("https://", "http://")):
            link = f"[{title.strip()}]({url.strip()})"
            if link not in links:
                links.append(link)
        if len(links) == 3:
            break
    return links


def _summary_claims(claims: list[GroundedClaim]) -> list[GroundedClaim]:
    lead = next((claim for claim in claims if claim.kind in {"fact", "inference"}), None)
    remaining = [claim for claim in claims if claim is not lead]
    priority = {"limitation": 0, "recommendation": 1, "fact": 2, "inference": 2}
    return ([lead] if lead is not None else []) + sorted(
        remaining,
        key=lambda claim: priority.get(claim.kind, 3),
    )


def _claims_relevant_to_question(
    question: str,
    claims: list[GroundedClaim],
) -> list[GroundedClaim]:
    """Keep a policy lookup from silently turning into a compliance assessment."""
    if not asks_internal_policy(question) or asks_policy_compliance(question):
        return claims
    return [
        claim
        for claim in claims
        if claim.scope != "current_process" or claim.kind == "limitation"
    ]


def _deterministic_evidence_fallback_claims(
    *,
    context: FinalAnswerEvidenceContext,
    existing_ids: set[str],
    excluded_evidence_ids: set[str] | None = None,
    preferred_origins: tuple[str, ...] = (),
) -> list[GroundedClaim]:
    excluded = excluded_evidence_ids or set()
    records = [
        record
        for record in context.evidence_catalog.records
        if record.reference.evidence_id not in excluded
        and record.origin in {
            "process_story", "process_tool", "process_documentation",
            "custom_analysis", "external_web",
        }
    ]
    if preferred_origins:
        priority = {origin: index for index, origin in enumerate(preferred_origins)}
        records.sort(key=lambda record: priority.get(record.origin, len(priority)))
    elif asks_internal_policy(context.question or ""):
        records.sort(key=lambda record: 0 if record.origin == "process_documentation" else 1)

    claims: list[GroundedClaim] = []
    for record in records:
        text = deterministic_record_text(record)
        if not text:
            continue
        claim_id = f"evidence-fallback-{len(claims) + 1}"
        suffix = 2
        while claim_id in existing_ids:
            claim_id = f"evidence-fallback-{len(claims) + 1}-{suffix}"
            suffix += 1
        scope = (
            "documented_policy" if record.origin == "process_documentation"
            else "external_context" if record.origin == "external_web"
            else "current_process"
        )
        claims.append(
            GroundedClaim(
                claim_id=claim_id,
                kind="fact",
                scope=scope,
                text=text,
                evidence_ids=[record.reference.evidence_id],
            )
        )
        existing_ids.add(claim_id)
        if len(claims) == 2:
            break
    return claims


def deterministic_record_text(record: RuntimeEvidenceRecord) -> str | None:
    payload = record.payload
    if record.origin == "external_web" and isinstance(payload, dict):
        description = payload.get("snippet") or payload.get("proof")
        if isinstance(description, str) and description.strip():
            title = payload.get("title") or record.reference.label or "External source"
            return f"{title}: {' '.join(description.split())[:420]}"
    if record.origin == "process_story" and isinstance(payload, dict):
        for item in payload.get("contexts", []):
            if isinstance(item, dict) and isinstance(item.get("observed_fact"), str):
                return " ".join(item["observed_fact"].split())[:500]
    if record.origin == "process_documentation" and isinstance(payload, dict):
        text = payload.get("text")
        if isinstance(text, str) and text.strip():
            label = record.reference.label or "Internal policy"
            return f"{label}: {' '.join(text.split())[:420]}"
    if record.origin == "process_tool":
        if record.tool_name == "get_activity_statistics" and isinstance(payload, list) and payload:
            item = payload[0]
            if isinstance(item, dict) and "activity" in item and "count" in item:
                return f"The most frequent recorded activity was {item['activity']} ({item['count']} events)."
        if record.tool_name == "get_average_waiting_times" and isinstance(payload, list) and payload:
            item = payload[0]
            if isinstance(item, dict):
                return (
                    f"The longest average recorded wait was {item.get('transition')} "
                    f"({item.get('waiting_hours')} hours across {item.get('case_count')} cases)."
                )
        if record.tool_name == "get_case_durations" and isinstance(payload, list) and payload:
            rows = [item for item in payload if isinstance(item, dict) and "duration_hours" in item]
            if rows:
                item = max(rows, key=lambda row: row["duration_hours"])
                return f"Case {item.get('case_id')} had the longest recorded duration ({item['duration_hours']} hours)."
        if record.tool_name == "detect_repeated_activities" and isinstance(payload, list):
            if payload:
                item = payload[0] if isinstance(payload[0], dict) else {}
                return (
                    f"Repeated-activity signals appeared in {len(payload)} cases; "
                    f"case {item.get('case_id')} had {item.get('repeat_count')} extra repetitions."
                )
            return "No repeated-activity signal was found in the recorded cases."
        if record.tool_name == "get_transition_waiting_times" and isinstance(payload, dict):
            if "average_waiting_hours" in payload:
                return (
                    f"{payload.get('transition')} averaged {payload.get('average_waiting_hours')} hours "
                    f"across {payload.get('number_of_cases')} cases."
                )
        if record.tool_name == "find_transitions_by_keyword" and isinstance(payload, list) and payload:
            item = payload[0]
            if isinstance(item, dict) and "transition" in item:
                return (
                    f"{item.get('transition')} averaged {item.get('average_waiting_hours')} hours "
                    f"in {item.get('count')} recorded transitions."
                )
    value = record.reference.value
    if record.origin == "custom_analysis" and value is not None:
        return f"{record.reference.label}: {' '.join(str(value).split())[:420]}"
    return None


def _selected_finding_fallback_claim(
    *,
    context: FinalAnswerEvidenceContext,
    existing_ids: set[str],
) -> GroundedClaim | None:
    question = (context.question or "").casefold()
    if not any(term in question for term in ("affected", "betroffen", "영향")):
        return None
    for record in context.evidence_catalog.records:
        if record.origin != "process_story" or not isinstance(record.payload, dict):
            continue
        for story_context in record.payload.get("contexts", []):
            if (
                not isinstance(story_context, dict)
                or story_context.get("context_type") != "finding"
            ):
                continue
            observed_fact = story_context.get("observed_fact")
            if not isinstance(observed_fact, str) or not observed_fact.strip():
                continue
            claim_id = "selected-finding-fallback"
            suffix = 2
            while claim_id in existing_ids:
                claim_id = f"selected-finding-fallback-{suffix}"
                suffix += 1
            prefix = (
                "Diese Vorgänge gehören zur betroffenen Gruppe, weil "
                if context.response_language == "German"
                else "These items are in the affected group because "
            )
            return GroundedClaim(
                claim_id=claim_id,
                kind="fact",
                scope="current_process",
                text=f"{prefix}{observed_fact.strip()}",
                evidence_ids=[record.reference.evidence_id],
            )
    return None


def _selected_finding_next_check_claim(
    *,
    context: FinalAnswerEvidenceContext,
    existing_ids: set[str],
) -> GroundedClaim | None:
    finding = _selected_finding_fallback_claim(context=context, existing_ids=existing_ids)
    if finding is None:
        return None
    claim_id = "selected-finding-next-check"
    suffix = 2
    while claim_id in existing_ids:
        claim_id = f"selected-finding-next-check-{suffix}"
        suffix += 1
    text = (
        "Prüfen Sie die betroffenen Vorgänge und Quelldaten, um die Ursache einzugrenzen."
        if context.response_language == "German"
        else "Review the affected items and source rows to narrow down the cause."
    )
    return GroundedClaim(
        claim_id=claim_id,
        kind="recommendation",
        scope="current_process",
        text=text,
        evidence_ids=finding.evidence_ids,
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
