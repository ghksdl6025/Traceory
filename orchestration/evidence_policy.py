from dataclasses import dataclass

@dataclass
class EvidencePolicy:
    needs_event_log: bool
    needs_waiting_time: bool
    needs_case_level_analysis: bool
    needs_documentation: bool
    needs_clarification_check: bool
    reason: str

def infer_required_evidence(user_question: str):
    '''
    Infer which evidence sources are required for a user question.

    This is intentionally deterministic and simple.
    The goal is not perfect intent classification yet.
    The goal is to prevent the LLM from skipping mandadory evidence.
    '''
    q = user_question.lower().strip()

    # 1. Plicy-only
    if ("what does the policy say" in q 
        or "according to the policy" in q
        or "what is the policy" in q
        or "policy say about" in q):
        return EvidencePolicy(
            needs_event_log=False,
            needs_waiting_time=False,
            needs_case_level_analysis=False,
            needs_documentation=True,
            needs_clarification_check=False,
            reason="The question requires policy documentation evidence."
        )
    
    waiting_keywords = [
        'too long',
        'slow',
        'delay',
        'delayed',
        'bottleneck',
        'waiting',
        'duration',
        'time spent',
        'taking too long',
        "problem",
        "problems",
        "issue",
        "issues",
        "wrong",
        "improve",
        "improvement",
        "opportunity",
    ]

    documentation_keywords = [
        "too long",
        "slow",
        "delay",
        "delayed",
        "sla",
        "policy",
        "compliant",
        "compliance",
        "violation",
        "violating",
        "target",
        "threshold",
        "check next",
        "what should i check",
        "why",
        "possible cause",
        "root cause",
    ]

    case_level_keywords = [
        "case",
        "cases",
        "outlier",
        "outliers",
        "violation",
        "violating",
        "sla",
        "too long",
        "loop",
        "loops",
        "rework",
        "workaround",
        "repeat",
        "repeated",
    ]

    overview_keywords = [
        "what is this log about",
        "what is the log about",
        "what is this event log about",
        "what is our event log about",
        "event log about",
        "describe this log",
        "describe this event log",
        "summarize this log",
        "summarize this event log",
        "overview",
        "what process",
        "problem in this log",
        "problems in this log",
        "issue in this log",
        "issues in this log",
        "anything wrong",
        "main problem",
        "main issue",
    ]

    clarification_keywords = [
        "approval",
        "shipment",
        "invoice",
        "payment",
        "delivery",
        "review",
    ]

    needs_waiting_time = any(
        keyword in q
        for keyword in waiting_keywords
    )

    needs_documentation = any(
        keyword in q
        for keyword in documentation_keywords
    )

    needs_case_level_analysis = any(
        keyword in q 
        for keyword in case_level_keywords
    )

    needs_event_log = needs_waiting_time or needs_case_level_analysis or any(
        keyword in q
        for keyword in [
            "activity",
            "variant",
            "throughput",
            "performance",
            "process",
            "slowest",
            "frequent",
            "frequency",
            "loop",
            "loops",
            "rework",
            "workaround",
            "repeat",
            "repeated",
        ]
    ) or any(keyword in q for keyword in overview_keywords)

    needs_clarification_check = any(
        keyword in q
        for keyword in clarification_keywords
    )

    reasons = []

    if needs_event_log:
        reasons.append("The question requires event-log evidence.")
    if needs_waiting_time:
        reasons.append("The question involves delay, duration, bottleneck, or waiting time.")
    if needs_case_level_analysis:
        reasons.append("The question may require per-case or outlier analysis.")
    if needs_documentation:
        reasons.append("The question requires policy/SLA/SOP documentation evidence.")
    if needs_clarification_check:
        reasons.append("The question mentions a business step that may map to one or more transitions.")

    if not reasons:
        reasons.append("No mandatory evidence source inferred from keywords.")

    return EvidencePolicy(
        needs_event_log=needs_event_log,
        needs_waiting_time=needs_waiting_time,
        needs_case_level_analysis=needs_case_level_analysis,
        needs_documentation=needs_documentation,
        needs_clarification_check=needs_clarification_check,
        reason="; ".join(reasons)
    )

def format_evidence_policy_for_agent(policy: EvidencePolicy) -> str:
    '''
    Convert the deterministic policy into a controller message that is passed to the agent together with the user question.
    '''
    requirements = []

    if policy.needs_event_log:
        requirements.append("- Use event-log evidence before answering.")

    if policy.needs_waiting_time:
        requirements.append("- Use waiting-time or transition analysis before answering.")

    if policy.needs_case_level_analysis:
        requirements.append("- Include per-case evidence or outlier evidence when relevant.")

    if policy.needs_documentation:
        requirements.append("- Retrieve process documentation before answering.")

    if policy.needs_clarification_check:
        requirements.append("- Check whether the mentioned business step maps to multiple possible transitions. "
        "If ambiguous, ask a clarification question.")

    if not requirements:
        requirements.append("- No mandatory evidence requirements inferred.")

    return (
        "Controller evidence policy:\n" + "\n".join(requirements)
        + "\nReason: " + policy.reason
    )
