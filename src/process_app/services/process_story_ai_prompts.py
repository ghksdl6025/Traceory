"""Build evidence-constrained prompts for Process Story prioritization."""

import json

from process_app.schemas.api_process_story import ProcessStory, StoryInference


def priority_prompt(
    story: ProcessStory,
    language: str,
    feedback: list[dict[str, str | None]] | None = None,
) -> str:
    candidates = [
        {
            "finding_id": finding.finding_id,
            "finding_type": finding.finding_type,
            "observed_fact": finding.observed_fact,
            "rank_score": finding.rank_score,
            "affected_case_count": finding.affected_case_count,
            "affected_share": round(finding.affected_case_count / story.scope.case_count, 6) if story.scope.case_count else 0,
            "confidence": finding.confidence.model_dump(mode="json"),
            "comparison": finding.comparison.model_dump(mode="json") if finding.comparison else None,
            "segment_concentration": finding.segment_concentration.model_dump(mode="json") if finding.segment_concentration else None,
            "limitations": finding.limitations,
            "evidence_refs": [reference.evidence_id for reference in finding.evidence_refs],
        }
        for finding in story.findings
    ]
    language_style = (
        "Say Rückerstattung instead of Refund, avoid Prozess when Bestellungen or Vorgänge is clearer, and use normal "
        "German sentence order. Write mechanisms and first steps as direct actions, for example 'Notieren Sie den Grund "
        "jeder Rückerstattung.' Never use noun fragments such as 'Einfaches Überwachen' or 'Prüfung der Zahlungswege'. "
        "The hypothesis must follow the natural shape 'Bei ... gibt es häufiger ...; die Ursache ist unklar.' Never write "
        "'führt zu Refunds'. Use simple infinitive titles such as 'Gründe für Rückerstattungen notieren', never hyphenated titles. "
        if language == "German"
        else "Use natural English throughout. Do not include words or examples from another language. Name the actual "
        "business outcome and supported segment in the hypothesis. Never say 'negative outcome pattern', 'lead', or "
        "'order process' when the supplied evidence names the outcome more clearly. "
    )
    return (
        "Choose one lead issue only from the supplied deterministic candidates. "
        "Do not calculate or invent a number, finding, case, SLA, observation, or evidence. "
        "Also provide an evidence-grounded business hypothesis as inference, clearly using uncertain "
        "language, with confidence, supporting_evidence_refs, counterevidence_refs, no more than two "
        "alternatives (each with hypothesis and supporting_evidence_refs), next_check, and limitations. "
        "When evidence supports a practical response, include one or two solution_options. Each must "
        "include title, mechanism, supporting_evidence_refs, effort, risk, tradeoff, reversible_first_step, "
        "success_measure, and up to three assumptions. Keep actions proposal-only and do not imply they were "
        "executed. Do not recommend blaming, disciplining, replacing, or removing a person or vendor from "
        "attribute concentration alone. A solution may use an unobserved mechanism only as an idea to test: "
        "name every missing fact in assumptions, keep the wording hypothetical, and make the first step gather "
        "evidence reversibly. Return no solution only when no safe test can be named. "
        "Previous user feedback may reject or correct an earlier interpretation. Treat it as user context, "
        "not as an observed event-log fact, and do not repeat a rejected interpretation without new support. "
        "Use exactly the requested keys. Put solution_options inside inference; never return potential_solutions. "
        "Use only low, medium, or high for confidence, effort, and risk. Evidence reference fields may contain "
        "only evidence_id values from a candidate, never finding_id values. alternative_finding_ids may contain "
        "only other supplied finding_id values. Include at least one credible alternative. Include a reversible "
        "solution option only when the supplied evidence supports it. Do not write digits in any explanatory text field. "
        "Use plain business language, no internal terms such as finding, candidate, rank score, "
        "Journey, mapping, bottleneck, or handoff. Write for a small-business owner with no analysis training. "
        "Use natural wording and word order in the requested language, not literal translation. Remove filler and "
        "obvious repeated subjects. Keep the hypothesis to one short sentence: state the business problem first, "
        "then say the cause is unknown when the supplied evidence does not prove it. "
        "Keep each solution title under eight words, its mechanism to one short sentence, and its first step to one "
        "short action. Use direct verbs and everyday words. Never expose raw column syntax such as "
        "'channel = Mobile'; write 'mobile orders' or another natural business phrase. "
        f"{language_style}"
        "Do not use high confidence for a cause inferred only from association or segment concentration. "
        "In hypothesis, name the observed business problem and any supported segment pattern, then say when the cause is unknown. "
        "Do not state an unobserved mechanism, remedy, system behavior, or operational change as fact; it may appear only "
        "as an assumption to test with a reversible first step. "
        "Keep the explanation under 180 characters, use no more than two short sentences, and cite evidence IDs from "
        "the selected candidate. Return JSON only with selected_finding_id, why_this_was_prioritized, "
        "alternative_finding_ids, cited_evidence_refs, and inference. "
        f"Write the explanation in {language}. Business context: "
        f"{json.dumps(story.business_context.model_dump(mode='json') if story.business_context else None, ensure_ascii=False)}. "
        f"Previous user feedback: {json.dumps(feedback or [], ensure_ascii=False)}. Candidates: "
        f"{json.dumps(candidates, ensure_ascii=False, sort_keys=True)}"
    )


def solution_verification_prompt(
    story: ProcessStory,
    finding_id: str | None,
    inference: StoryInference,
) -> str:
    finding = next((item for item in story.findings if item.finding_id == finding_id), None)
    evidence = [
        {"evidence_id": item.evidence_id, "label": item.label}
        for item in (finding.evidence_refs if finding else [])
    ]
    return (
        "Act as a conservative final reviewer of proposed business actions. Return JSON only with "
        "supported_solution_indexes. Keep an option only when its cited evidence supports the observed "
        "problem, every required but unobserved fact or capability is explicitly named in assumptions, "
        "the first step tests or observes the idea reversibly, and the option does not assume authority "
        "to change people, vendors, systems, policies, prices, or customer communication. Reject an option "
        "that asserts an unobserved cause such as payment failure, staffing shortage, latency, demand, or "
        "system behavior without naming it as an assumption to test. Indexes are zero-based. Input: "
        f"{json.dumps({'hypothesis': inference.hypothesis, 'evidence': evidence, 'solutions': [item.model_dump(mode='json') for item in inference.solution_options]}, ensure_ascii=False)}"
    )
