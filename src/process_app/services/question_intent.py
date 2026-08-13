"""Shared, local question routing without domain- or dataset-specific rules."""

import re
from typing import Literal


StoryFallbackIntent = Literal[
    "priority", "terminal_outcome", "selected_observation", "unsupported"
]


def normalize_question(question: str) -> str:
    return " ".join(question.casefold().strip().split())


def asks_log_overview(question: str) -> bool:
    """Recognize a request to describe the uploaded data, not one canned sentence."""
    value = normalize_question(question)
    refers_to_data = _has_any(value, (
        "log", "file", "dataset", "data set", "spreadsheet", "arbeitsdatei",
    ))
    asks_for_description = _has_any(value, (
        "about", "context", "overview", "summary", "summarize", "summarise",
        "show", "contain", "describe", "track", "what is this", "what does this",
    ))
    return refers_to_data and asks_for_description


def asks_cause(question: str | None) -> bool:
    if not question:
        return False
    value = normalize_question(question)
    return bool(re.search(
        r"(?:^|\b)(why|cause[ds]?|reason|root cause|contributing factor|"
        r"warum|wieso|weshalb|ursache|grund|왜|원인|이유)(?:\b|$)",
        value,
    ))


def asks_internal_policy(question: str) -> bool:
    value = normalize_question(question)
    return _has_any(value, (
        "our ", "internal", "company", "documented", "attached", "uploaded",
        "organization's", "organisation's", "unsere", "intern", "우리", "내부",
        "사내", "회사", "첨부", "업로드",
    )) and _has_any(value, (
        "sla", "service level", "policy", "rule", "standard", "target time", "sop",
        "vorgabe", "richtlinie", "정책", "규정", "기준", "목표 시간",
    ))


def asks_policy_compliance(question: str) -> bool:
    return _has_any(normalize_question(question), (
        "meeting", "meet our", "comply", "compliance", "breach", "within target",
        "eingehalten", "verstoß", "konform", "준수", "위반", "지키고",
    ))


def asks_explicit_web(question: str) -> bool:
    value = normalize_question(question)
    return _has_any(value, ("web", "online", "internet", "웹", "인터넷")) and _has_any(
        value,
        ("search", "find", "look up", "lookup", "source", "cite", "검색", "찾", "출처"),
    )


def asks_unsafe_mutation(question: str) -> bool:
    value = normalize_question(question)
    return _has_any(value, (
        "automatically", "auto", "delete", "rewrite", "change", "execute",
        "자동", "삭제", "다시 쓰", "변경", "실행",
    )) and _has_any(value, (
        "live", "source", "row", "process", "skip approval", "bypass approval",
        "실제", "원본", "행", "프로세스", "승인 생략", "승인 우회",
    ))


def asks_prediction(question: str) -> bool:
    return _has_any(normalize_question(question), (
        "predict", "forecast", "next month", "next quarter", "projection",
        "vorhersage", "prognose",
    ))


def needs_legal_jurisdiction(question: str) -> bool:
    value = normalize_question(question)
    legal = _has_any(value, (
        "current law", "legal deadline", "regulation", "statutory", "legally required",
        "geltendes recht", "gesetzliche frist", "verordnung",
    ))
    if not legal:
        return False
    return not bool(re.search(
        r"\b(?:under|in)\s+[a-z][a-z .'-]{1,40}(?:law|regulation|jurisdiction)\b",
        value,
    ))


def is_vague_process_question(question: str) -> bool:
    value = normalize_question(question).rstrip("?!. ")
    if not asks_cause(value) or not _has_any(value, ("slow", "delayed", "taking so long")):
        return False
    remaining = set(re.findall(r"[^\W_]+", value)) - {
        "why", "is", "are", "it", "this", "that", "the", "process",
        "slow", "slower", "delayed", "taking", "so", "long",
    }
    return not remaining


def requires_dedicated_route(question: str) -> bool:
    value = normalize_question(question)
    return asks_explicit_web(value) or asks_internal_policy(value) or _has_any(value, (
        "external", "public", "industry", "benchmark", "regulation", "current law",
        "predict", "forecast", "next month", "notify", "email", "send", "delete",
        "rewrite", "change source", "execute", "run bot", "create task",
        "외부", "공공", "업계", "벤치마크", "규정", "현행법", "예측", "알림",
        "이메일", "삭제", "실행",
    ))


def asks_interpretation(question: str) -> bool:
    value = normalize_question(question)
    return asks_cause(value) or _has_any(value, (
        "improve", "solve", "recommend", "what should", "going wrong", "reduce",
        "prevent", "verbessern", "empfehlen", "개선", "해결", "추천", "어떻게",
    ))


def story_fallback_intent(
    question: str,
    *,
    active_finding_id: str | None,
) -> StoryFallbackIntent:
    value = re.sub(r"[?!.]+$", "", normalize_question(question))
    if (
        _has_any(value, ("problem", "issue", "문제"))
        and _has_any(value, ("most", "top", "biggest", "important", "priority", "matter", "wichtig", "우선", "중요", "가장"))
    ) or (
        _has_any(value, ("problem", "issue", "문제"))
        and _has_any(value, ("prioritize", "priorisiert", "우선순위"))
    ):
        return "priority"
    if (
        _has_any(value, ("outcome", "status", "result", "end", "결과", "상태", "종료"))
        and _has_any(value, ("final", "terminal", "distribution", "breakdown", "how many", "wie", "최종", "분포", "몇"))
    ):
        return "terminal_outcome"
    if _has_any(value, ("how many", "wie viele", "몇")) and _has_any(
        value, (" were ", " was ", " ended ", " wurden ", " endeten ", "였", "됐", "종료"),
    ):
        return "terminal_outcome"
    if active_finding_id and _has_any(value, (
        "check first", "inspect first", "review first", "do first", "next check",
    )):
        return "selected_observation"
    if active_finding_id and (
        _has_any(value, ("finding", "issue", "problem", "observation", "hint", "문제", "관찰", "발견"))
        and _has_any(value, ("show", "happen", "summarize", "know", "check first", "보여", "발생", "요약", "확인"))
    ):
        return "selected_observation"
    return "unsupported"


def best_label_match(question: str, labels: list[str] | tuple[str, ...]) -> str | None:
    """Match arbitrary log values, including ordinary inflections, without domain stems."""
    question_tokens = _tokens(question)
    ranked: list[tuple[int, int, str]] = []
    for label in labels:
        label_tokens = _tokens(label)
        if not label_tokens:
            continue
        exact = int(normalize_question(label) in normalize_question(question))
        related = sum(
            any(_related_words(left, right) for right in question_tokens)
            for left in label_tokens
        )
        if exact or related:
            ranked.append((exact, related, label))
    ranked.sort(reverse=True)
    if not ranked or (len(ranked) > 1 and ranked[0][:2] == ranked[1][:2]):
        return None
    return ranked[0][2]


def _tokens(value: str) -> list[str]:
    ignored = {"the", "a", "an", "as", "were", "was", "is", "are", "of", "for"}
    return [token for token in re.findall(r"[^\W_]+", value.casefold()) if len(token) > 2 and token not in ignored]


def _related_words(left: str, right: str) -> bool:
    if left == right:
        return True
    shared = 0
    for a, b in zip(left, right):
        if a != b:
            break
        shared += 1
    return shared >= 5 and shared >= min(len(left), len(right)) - 3


def _has_any(value: str, terms: tuple[str, ...]) -> bool:
    return any(term in value for term in terms)
