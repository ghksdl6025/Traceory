import json
import math
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any, Literal

from pydantic import BaseModel, Field

from orchestration.followup_routes import FollowUpRouteResult
from orchestration.runtime_evidence_normalizer import (
    build_external_web_evidence_catalog,
    merge_runtime_evidence_catalogs,
)
from pi_schemas.multi_agent import (
    ActionExecutionResult,
    ApprovalRequest,
    MultiAgentDiagnosisAnswer,
)
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog
from web_evidence.schemas import ExternalWebEvidenceResult


MAX_PROMPT_EVIDENCE_RECORDS = 30
MAX_PROMPT_PAYLOAD_ITEMS = 25
MAX_PROMPT_STRING_CHARS = 4000
MAX_PROMPT_RECORD_PAYLOAD_CHARS = 8000
MAX_PROMPT_EVIDENCE_CHARS = 60000
MAX_PROMPT_PAYLOAD_DEPTH = 6

_TRUNCATED = "[truncated]"
_NESTED_OMITTED = "[nested value omitted]"
_UNSUPPORTED_OMITTED = "[unsupported value omitted]"
_LOCAL_PATH_OMITTED = "[local path omitted]"


class FinalAnswerEvidenceContext(BaseModel):
    question: str | None = None
    initial_answer: MultiAgentDiagnosisAnswer
    followup_result: FollowUpRouteResult | None = None
    external_web_evidence: ExternalWebEvidenceResult | None = None
    event_log_evidence: dict[str, Any] | None = None
    approval_request: ApprovalRequest | None = None
    action_execution_result: ActionExecutionResult | None = None
    evidence_catalog: RuntimeEvidenceCatalog = Field(
        default_factory=RuntimeEvidenceCatalog
    )
    evidence_types_available: list[str] = Field(default_factory=list)
    ready_for_final_answer: bool = False
    missing_items: list[str] = Field(default_factory=list)
    response_language: Literal["English", "German"] = "English"


def build_final_answer_evidence_context(
    *,
    question: str | None = None,
    initial_answer: MultiAgentDiagnosisAnswer,
    followup_result: FollowUpRouteResult | None = None,
    evidence_catalog: RuntimeEvidenceCatalog | None = None,
    response_language: Literal["English", "German"] = "English",
) -> FinalAnswerEvidenceContext:
    external_web_evidence = _extract_external_web_evidence(followup_result)
    event_log_evidence = _extract_event_log_evidence(followup_result)
    catalogs = [evidence_catalog or RuntimeEvidenceCatalog()]
    if external_web_evidence is not None:
        catalogs.append(build_external_web_evidence_catalog(external_web_evidence))
    merged_catalog = merge_runtime_evidence_catalogs(*catalogs)

    origins = {record.origin for record in merged_catalog.records}
    source_types = {
        record.reference.source_type for record in merged_catalog.records
    }
    evidence_types_available = [
        evidence_type
        for evidence_type, available in (
            ("event_log", "event_log" in source_types),
            ("process_documentation", "process_documentation" in source_types),
            ("external_web", "external_web" in source_types),
            ("user_confirmation", "user_confirmation" in source_types),
        )
        if available
    ]
    usable_external_web = "external_web" in origins
    usable_custom_analysis = "custom_analysis" in origins
    ready_for_final_answer = (
        initial_answer.final_answer_ready
        or usable_external_web
        or usable_custom_analysis
    )
    missing_items = [] if ready_for_final_answer else list(initial_answer.missing_items)

    return FinalAnswerEvidenceContext(
        question=question,
        initial_answer=initial_answer,
        followup_result=followup_result,
        external_web_evidence=external_web_evidence,
        event_log_evidence=event_log_evidence,
        evidence_catalog=merged_catalog,
        evidence_types_available=evidence_types_available,
        ready_for_final_answer=ready_for_final_answer,
        missing_items=missing_items,
        response_language=response_language,
    )


def build_final_answer_prompt_payload(
    context: FinalAnswerEvidenceContext,
) -> dict[str, Any]:
    followup = context.followup_result
    external = context.external_web_evidence
    payload: dict[str, Any] = {
        "question": context.question,
        "initial_answer": context.initial_answer.model_dump(mode="json"),
        "followup": (
            {
                "handled": followup.handled,
                "route": followup.route,
                "status": followup.status,
                "message": followup.message,
            }
            if followup is not None
            else None
        ),
        "external_web_request": (
            external.request.model_dump(mode="json") if external is not None else None
        ),
        "external_web_status": (
            {
                "status": external.status,
                "provider_name": external.provider_name,
            }
            if external is not None
            else None
        ),
        "evidence_catalog": _prompt_evidence_catalog(context.evidence_catalog),
        "custom_analysis_status": _custom_analysis_status(
            context.event_log_evidence,
            evidence_admitted=any(
                record.origin == "custom_analysis"
                for record in context.evidence_catalog.records
            ),
        ),
        "approval_request": (
            context.approval_request.model_dump(mode="json")
            if context.approval_request is not None
            else None
        ),
        "action_execution_result": (
            context.action_execution_result.model_dump(mode="json")
            if context.action_execution_result is not None
            else None
        ),
        "evidence_types_available": list(context.evidence_types_available),
        "ready_for_final_answer": context.ready_for_final_answer,
        "missing_items": list(context.missing_items),
    }
    return payload


def _custom_analysis_status(
    evidence: dict[str, Any] | None,
    *,
    evidence_admitted: bool,
) -> dict[str, Any] | None:
    if evidence is None:
        return None
    return {
        "present": True,
        "tool_name": _safe_status_string(evidence.get("tool_name")),
        "status": _safe_status_string(evidence.get("status")),
        "executed_once": evidence.get("executed_once") is True,
        "validation_status": _safe_status_string(evidence.get("validation_status")),
        "sandbox_status": _safe_status_string(evidence.get("sandbox_status")),
        "registration_status": _safe_status_string(evidence.get("registration_status")),
        "registered_readonly": evidence.get("registered_readonly") is True,
        "production_executed": evidence.get("production_executed") is True,
        "business_action_executed": evidence.get("business_action_executed") is True,
        "evidence_admitted": evidence_admitted,
    }


def _safe_status_string(value: Any) -> str | None:
    return value if isinstance(value, str) and not _is_absolute_local_path(value) else None


def _prompt_evidence_catalog(catalog: RuntimeEvidenceCatalog) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    candidates = catalog.records[:MAX_PROMPT_EVIDENCE_RECORDS]
    projected_warnings, _ = _project_value(catalog.warnings, depth=0)
    while projected_warnings and len(json.dumps(
        {
            "record_count": len(catalog.records),
            "included_record_count": 0,
            "omitted_record_count": len(catalog.records),
            "records": [],
            "warnings": projected_warnings,
        },
        ensure_ascii=False,
        sort_keys=True,
    )) > MAX_PROMPT_EVIDENCE_CHARS:
        projected_warnings.pop()
    for record in candidates:
        preview, truncated = _project_value(record.payload, depth=0)
        encoded_preview = json.dumps(
            preview, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        if len(encoded_preview) > MAX_PROMPT_RECORD_PAYLOAD_CHARS:
            _fit_payload_preview(preview, MAX_PROMPT_RECORD_PAYLOAD_CHARS)
            truncated = True
        reference = record.reference
        scalar_values = {}
        for key, value in {
            "evidence_id": reference.evidence_id,
            "source_type": reference.source_type,
            "label": reference.label,
            "value": reference.value,
            "origin": record.origin,
            "tool_name": record.tool_name,
            "evidence_key": record.evidence_key,
        }.items():
            scalar_values[key], scalar_truncated = _project_value(value, depth=0)
            truncated = truncated or scalar_truncated
        projected_record = {
            **scalar_values,
            "payload_preview": preview,
            "payload_truncated": truncated,
        }
        candidate_section = {
            "record_count": len(catalog.records),
            "included_record_count": len(records) + 1,
            "omitted_record_count": len(catalog.records) - len(records) - 1,
            "records": [*records, projected_record],
            "warnings": projected_warnings,
        }
        if len(json.dumps(candidate_section, ensure_ascii=False, sort_keys=True)) > MAX_PROMPT_EVIDENCE_CHARS:
            break
        records.append(projected_record)

    return {
        "record_count": len(catalog.records),
        "included_record_count": len(records),
        "omitted_record_count": len(catalog.records) - len(records),
        "records": records,
        "warnings": projected_warnings,
    }


def _project_value(value: Any, *, depth: int) -> tuple[Any, bool]:
    if value is None or isinstance(value, (bool, int)):
        return value, False
    if isinstance(value, float):
        return (value, False) if math.isfinite(value) else (_UNSUPPORTED_OMITTED, True)
    if isinstance(value, str):
        if _is_absolute_local_path(value):
            return _LOCAL_PATH_OMITTED, True
        if len(value) > MAX_PROMPT_STRING_CHARS:
            return _truncate_string(value, MAX_PROMPT_STRING_CHARS), True
        return value, False
    if depth >= MAX_PROMPT_PAYLOAD_DEPTH:
        return _NESTED_OMITTED, True
    if isinstance(value, list):
        output = []
        truncated = len(value) > MAX_PROMPT_PAYLOAD_ITEMS
        for item in value[:MAX_PROMPT_PAYLOAD_ITEMS]:
            projected, item_truncated = _project_value(item, depth=depth + 1)
            output.append(projected)
            truncated = truncated or item_truncated
        return output, truncated
    if isinstance(value, dict):
        keys = sorted(key for key in value if isinstance(key, str))
        output = {}
        truncated = len(keys) != len(value) or len(keys) > MAX_PROMPT_PAYLOAD_ITEMS
        for key in keys[:MAX_PROMPT_PAYLOAD_ITEMS]:
            projected, item_truncated = _project_value(value[key], depth=depth + 1)
            output[key] = projected
            truncated = truncated or item_truncated
        return output, truncated
    return _UNSUPPORTED_OMITTED, True


def _truncate_string(value: str, limit: int) -> str:
    return value[: max(0, limit - len(_TRUNCATED))] + _TRUNCATED


def _fit_payload_preview(value: Any, limit: int) -> None:
    while len(json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )) > limit:
        candidates: list[tuple[int, Any, Any, str]] = []
        _shrink_candidates(value, candidates)
        if not candidates:
            return
        _, parent, key, kind = max(
            candidates,
            key=lambda item: (
                {"list": 3, "string": 2, "dict": 1}[item[3]],
                item[0],
            ),
        )
        if kind == "list":
            parent.pop()
        elif kind == "string":
            current = parent[key]
            parent[key] = _truncate_string(current, max(len(_TRUNCATED), len(current) // 2))
        else:
            del parent[key]


def _shrink_candidates(
    value: Any,
    candidates: list[tuple[int, Any, Any, str]],
) -> None:
    if isinstance(value, list):
        if value:
            candidates.append((len(json.dumps(value, ensure_ascii=False)), value, None, "list"))
        for item in value:
            _shrink_candidates(item, candidates)
    elif isinstance(value, dict):
        if value:
            last_key = sorted(value)[-1]
            candidates.append((len(json.dumps(value, ensure_ascii=False)), value, last_key, "dict"))
        for key, item in value.items():
            if isinstance(item, str) and len(item) > len(_TRUNCATED):
                candidates.append((len(item), value, key, "string"))
            else:
                _shrink_candidates(item, candidates)


def _is_absolute_local_path(value: str) -> bool:
    if "://" in value:
        return False
    return PureWindowsPath(value).is_absolute() or PurePosixPath(value).is_absolute()


def _extract_external_web_evidence(
    followup_result: FollowUpRouteResult | None,
) -> ExternalWebEvidenceResult | None:
    if followup_result is None:
        return None
    raw_result: Any = followup_result.metadata.get("web_evidence_result")
    if raw_result is None:
        return None
    return ExternalWebEvidenceResult.model_validate(raw_result)


def _extract_event_log_evidence(
    followup_result: FollowUpRouteResult | None,
) -> dict[str, Any] | None:
    if followup_result is None:
        return None
    raw_result = followup_result.metadata.get("custom_execution_result")
    if not isinstance(raw_result, dict):
        return None
    if raw_result.get("evidence_type") != "event_log":
        return None
    return raw_result
