import hashlib
import json
import math
from pathlib import PurePosixPath
from typing import Any

from pi_schemas.evidence import EvidenceRef
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog, RuntimeEvidenceRecord
from tool_registry.custom_function_schemas import (
    CustomAnalysisExecutionResult,
    CustomFunctionLifecycleStatus,
)
from web_evidence.schemas import ExternalWebEvidenceResult


_EVENT_LOG_LABELS = {
    "find_transitions_by_keyword": "Transitions matching the requested business term",
    "get_average_waiting_times": "Average waiting times by transition",
    "get_activity_statistics": "Activity frequency statistics",
    "get_case_durations": "Case duration statistics",
    "get_transition_waiting_times": "Waiting times for the selected transition",
    "detect_repeated_activities": "Repeated activity and rework signals",
}
_DOCUMENTATION_TOOL = "retrieve_process_policy"
_CUSTOM_INCOMPLETE = (
    "Custom analysis result was not admitted because its execution contract was incomplete."
)
_CUSTOM_SAFETY_INCOMPLETE = (
    "Custom analysis result was not admitted because its safety checks were incomplete."
)
_CUSTOM_DIGEST_INVALID = (
    "Custom analysis result was not admitted because no valid implementation digest was available."
)
_CUSTOM_OUTPUT_INVALID = (
    "Custom analysis result was not admitted because its output was not JSON serializable."
)
_CUSTOM_NOT_SUCCESSFUL = (
    "Custom analysis result was not admitted because it did not complete successfully."
)


def build_custom_analysis_evidence_catalog(
    *,
    execution_result: CustomAnalysisExecutionResult | dict[str, Any] | None,
    implementation_sha256: str | None,
    analysis_context: dict[str, Any] | None = None,
) -> RuntimeEvidenceCatalog:
    if execution_result is None:
        return RuntimeEvidenceCatalog(warnings=[_CUSTOM_INCOMPLETE])

    if isinstance(execution_result, dict):
        required = {
            "status",
            "execution_result",
            "error",
            "timed_out",
            "executed_once",
            "evidence_type",
            "validation_status",
            "sandbox_status",
            "registration_status",
            "registered_readonly",
            "production_executed",
            "business_action_executed",
        }
        if not required.issubset(execution_result):
            return RuntimeEvidenceCatalog(warnings=[_CUSTOM_INCOMPLETE])
        try:
            result = CustomAnalysisExecutionResult.model_validate(execution_result)
        except Exception:
            return RuntimeEvidenceCatalog(warnings=[_CUSTOM_INCOMPLETE])
    elif isinstance(execution_result, CustomAnalysisExecutionResult):
        result = execution_result.model_copy(deep=True)
    else:
        return RuntimeEvidenceCatalog(warnings=[_CUSTOM_INCOMPLETE])

    digest = _normalized_sha256(implementation_sha256)
    if digest is None:
        return RuntimeEvidenceCatalog(warnings=[_CUSTOM_DIGEST_INVALID])
    if (
        result.status != CustomFunctionLifecycleStatus.EXECUTED_AS_EVENT_LOG_EVIDENCE
        or not result.executed_once
        or result.evidence_type != "event_log"
        or result.execution_result is None
        or bool(_non_empty_string(result.error))
        or result.timed_out
    ):
        return RuntimeEvidenceCatalog(warnings=[_CUSTOM_NOT_SUCCESSFUL])
    if (
        result.validation_status
        != CustomFunctionLifecycleStatus.STATIC_VALIDATION_PASSED
        or result.sandbox_status
        != CustomFunctionLifecycleStatus.SANDBOX_TEST_PASSED
        or result.registration_status
        != CustomFunctionLifecycleStatus.REGISTERED_READONLY
        or not result.registered_readonly
        or result.production_executed
        or result.business_action_executed
    ):
        return RuntimeEvidenceCatalog(warnings=[_CUSTOM_SAFETY_INCOMPLETE])
    if not _is_json_safe(result.execution_result):
        return RuntimeEvidenceCatalog(warnings=[_CUSTOM_OUTPUT_INVALID])

    context = analysis_context if isinstance(analysis_context, dict) else {}
    dataset = context.get("dataset") if isinstance(context.get("dataset"), dict) else {}
    source_log_id = _non_empty_string(dataset.get("log_id"))
    source_filename = _basename(dataset.get("filename"))
    tool_name = _non_empty_string(result.tool_name)
    scope = {
        "source_type": "event_log",
        "source_log_id": source_log_id,
        "filter": context.get("filter", {}),
        "proposal_id": result.proposal_id,
        "tool_name": result.tool_name,
        "implementation_sha256": digest,
        "execution_result": result.execution_result,
    }
    evidence_digest = _digest(scope)
    if evidence_digest is None:
        return RuntimeEvidenceCatalog(warnings=[_CUSTOM_OUTPUT_INVALID])
    payload = {
        "proposal_id": result.proposal_id,
        "tool_name": result.tool_name,
        "implementation_sha256": digest,
        "execution_result": result.execution_result,
        "output_summary": result.output_summary,
        "evidence_type": result.evidence_type,
        "executed_once": result.executed_once,
        "validation_status": result.validation_status.value,
        "sandbox_status": result.sandbox_status.value,
        "registration_status": result.registration_status.value,
        "registered_readonly": result.registered_readonly,
        "production_executed": result.production_executed,
        "business_action_executed": result.business_action_executed,
    }
    return RuntimeEvidenceCatalog(
        records=[
            RuntimeEvidenceRecord(
                reference=EvidenceRef(
                    evidence_id=f"runtime-custom-analysis-{evidence_digest}",
                    source_type="event_log",
                    source_log_id=source_log_id,
                    source_filename=source_filename,
                    label=(
                        f"Custom read-only analysis: {tool_name}"
                        if tool_name
                        else "Custom read-only event-log analysis"
                    ),
                    value=(
                        _non_empty_string(result.output_summary)
                        or _summary_value(result.execution_result)
                    ),
                ),
                origin="custom_analysis",
                tool_name=result.tool_name,
                evidence_key="custom_analysis_result",
                payload=payload,
            )
        ]
    )


def build_external_web_evidence_catalog(
    result: ExternalWebEvidenceResult,
) -> RuntimeEvidenceCatalog:
    if result.status == "no_results":
        return RuntimeEvidenceCatalog(
            warnings=["External web search returned no usable evidence."]
        )
    if result.status == "failed":
        return RuntimeEvidenceCatalog(
            warnings=["External web search failed before usable evidence was produced."]
        )

    records: list[RuntimeEvidenceRecord] = []
    seen: set[str] = set()
    skipped = False
    approved = False
    for item in result.items:
        if not item.should_use_as_evidence:
            skipped = True
            continue
        approved = True
        title = _non_empty_string(item.title)
        url = _non_empty_string(item.url)
        proof = _non_empty_string(item.proof)
        snippet = _non_empty_string(item.snippet)
        if not title or not url or not (proof or snippet):
            skipped = True
            continue
        scope = {
            "request": {
                "query": result.request.query,
                "objective": result.request.objective,
            },
            "item": {
                "title": item.title,
                "url": item.url,
                "snippet": item.snippet,
                "proof": item.proof,
                "source_name": item.source_name,
                "citation_label": item.citation_label,
                "source_category": item.source_category,
                "domain_relevance": item.domain_relevance,
                "evidence_strength": item.evidence_strength,
                "limitations": item.limitations,
            },
        }
        digest = _digest(scope)
        if digest is None:
            skipped = True
            continue
        evidence_id = f"runtime-external-web-{digest}"
        if evidence_id in seen:
            continue
        seen.add(evidence_id)
        records.append(
            RuntimeEvidenceRecord(
                reference=EvidenceRef(
                    evidence_id=evidence_id,
                    source_type="external_web",
                    label=_non_empty_string(item.citation_label) or title,
                    value=proof or snippet,
                ),
                origin="external_web",
                tool_name="external_web_search",
                evidence_key="external_web_evidence",
                payload=item.model_dump(mode="json"),
            )
        )

    warnings: list[str] = []
    if not records and not approved:
        warnings.append("External web search returned no items approved for evidence use.")
    elif skipped:
        warnings.append("Skipped external web items that were not approved for evidence use.")
    return RuntimeEvidenceCatalog(records=records, warnings=warnings)


def merge_runtime_evidence_catalogs(
    *catalogs: RuntimeEvidenceCatalog,
) -> RuntimeEvidenceCatalog:
    records: list[RuntimeEvidenceRecord] = []
    warnings: list[str] = []
    evidence_ids: set[str] = set()
    for catalog in catalogs:
        for record in catalog.records:
            evidence_id = record.reference.evidence_id
            if evidence_id not in evidence_ids:
                evidence_ids.add(evidence_id)
                records.append(record.model_copy(deep=True))
        for warning in catalog.warnings:
            if warning not in warnings:
                warnings.append(warning)
    return RuntimeEvidenceCatalog(records=records, warnings=warnings)


def build_runtime_evidence_catalog(
    *,
    collected_evidence: dict[str, Any],
    analysis_context: dict[str, Any] | None = None,
) -> RuntimeEvidenceCatalog:
    context = analysis_context if isinstance(analysis_context, dict) else {}
    dataset = context.get("dataset") if isinstance(context.get("dataset"), dict) else {}
    source_log_id = _non_empty_string(dataset.get("log_id"))
    source_filename = _basename(dataset.get("filename"))
    filter_scope = context.get("filter", {})
    purposes = _step_purposes(collected_evidence.get("analysis_plan"))
    records: list[RuntimeEvidenceRecord] = []
    warnings: list[str] = []
    seen: set[str] = set()

    tool_calls = collected_evidence.get("tool_calls", [])
    if not isinstance(tool_calls, list):
        return RuntimeEvidenceCatalog(
            warnings=["Skipped malformed tool call evidence metadata."]
        )

    for call in tool_calls:
        if not isinstance(call, dict):
            _warn(warnings, "Skipped malformed tool call evidence metadata.")
            continue
        if call.get("status") != "succeeded":
            continue
        tool_name = _non_empty_string(call.get("tool_name"))
        evidence_key = _non_empty_string(call.get("evidence_key"))
        if not tool_name or not evidence_key:
            _warn(warnings, "Skipped malformed tool call evidence metadata.")
            continue
        if evidence_key not in collected_evidence:
            continue
        payload = collected_evidence[evidence_key]
        if tool_name == _DOCUMENTATION_TOOL:
            _append_documentation_records(
                records=records,
                warnings=warnings,
                seen=seen,
                payload=payload,
                source_log_id=source_log_id,
                tool_name=tool_name,
                evidence_key=evidence_key,
            )
        elif tool_name in _EVENT_LOG_LABELS:
            record = _event_log_record(
                payload=payload,
                source_log_id=source_log_id,
                source_filename=source_filename,
                filter_scope=filter_scope,
                tool_name=tool_name,
                evidence_key=evidence_key,
                label=purposes.get((tool_name, evidence_key)) or _EVENT_LOG_LABELS[tool_name],
            )
            if record is None:
                _warn(warnings, f"Skipped non-JSON process evidence for {tool_name}.")
            elif record.reference.evidence_id not in seen:
                seen.add(record.reference.evidence_id)
                records.append(record)

    return RuntimeEvidenceCatalog(records=records, warnings=warnings)


def _event_log_record(
    *,
    payload: Any,
    source_log_id: str | None,
    source_filename: str | None,
    filter_scope: Any,
    tool_name: str,
    evidence_key: str,
    label: str,
) -> RuntimeEvidenceRecord | None:
    scope = {
        "source_type": "event_log",
        "source_log_id": source_log_id,
        "filter": filter_scope,
        "tool_name": tool_name,
        "evidence_key": evidence_key,
        "payload": payload,
    }
    digest = _digest(scope)
    if digest is None:
        return None
    return RuntimeEvidenceRecord(
        reference=EvidenceRef(
            evidence_id=f"runtime-event-log-{digest}",
            source_type="event_log",
            label=label,
            source_log_id=source_log_id,
            source_filename=source_filename,
            value=_summary_value(payload),
        ),
        origin="process_tool",
        tool_name=tool_name,
        evidence_key=evidence_key,
        payload=payload,
    )


def _append_documentation_records(
    *,
    records: list[RuntimeEvidenceRecord],
    warnings: list[str],
    seen: set[str],
    payload: Any,
    source_log_id: str | None,
    tool_name: str,
    evidence_key: str,
) -> None:
    if payload is None or payload == []:
        _warn(
            warnings,
            "retrieve_process_policy returned no referenceable documentation chunks.",
        )
        return
    if not isinstance(payload, list):
        _warn(
            warnings,
            "retrieve_process_policy returned an unsupported result shape.",
        )
        return

    for chunk in payload:
        text = chunk.get("text") if isinstance(chunk, dict) else None
        if not isinstance(text, str) or not text.strip() or _digest(chunk) is None:
            _warn(
                warnings,
                "Skipped malformed documentation evidence from retrieve_process_policy.",
            )
            continue
        source_filename = _basename(chunk.get("source_name"))
        heading = _non_empty_string(chunk.get("heading"))
        scope = {
            "source_type": "process_documentation",
            "source_log_id": source_log_id,
            "tool_name": tool_name,
            "evidence_key": evidence_key,
            "source_name": source_filename,
            "chunk_id": chunk.get("chunk_id"),
            "heading": heading,
            "text": text,
        }
        digest = _digest(scope)
        if digest is None:
            _warn(
                warnings,
                "Skipped malformed documentation evidence from retrieve_process_policy.",
            )
            continue
        evidence_id = f"runtime-document-{digest}"
        if evidence_id in seen:
            continue
        seen.add(evidence_id)
        records.append(
            RuntimeEvidenceRecord(
                reference=EvidenceRef(
                    evidence_id=evidence_id,
                    source_type="process_documentation",
                    label=heading or source_filename or "Process documentation",
                    source_log_id=source_log_id,
                    source_filename=source_filename,
                    value=text,
                ),
                origin="process_documentation",
                tool_name=tool_name,
                evidence_key=evidence_key,
                payload=chunk,
            )
        )


def _step_purposes(analysis_plan: Any) -> dict[tuple[str, str], str]:
    if not isinstance(analysis_plan, dict) or not isinstance(analysis_plan.get("steps"), list):
        return {}
    purposes: dict[tuple[str, str], str] = {}
    for step in analysis_plan["steps"]:
        if not isinstance(step, dict):
            continue
        tool_name = _non_empty_string(step.get("tool_name"))
        evidence_key = _non_empty_string(step.get("evidence_key"))
        purpose = _non_empty_string(step.get("purpose"))
        if tool_name and evidence_key and purpose:
            purposes.setdefault((tool_name, evidence_key), purpose)
    return purposes


def _digest(value: Any) -> str | None:
    if not _is_json_safe(value):
        return None
    try:
        canonical = json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _is_json_safe(value: Any) -> bool:
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_is_json_safe(item) for item in value)
    if isinstance(value, dict):
        return all(
            isinstance(key, str) and _is_json_safe(item)
            for key, item in value.items()
        )
    return False


def _summary_value(payload: Any) -> str | float | int | bool | None:
    if isinstance(payload, list):
        return f"{len(payload)} records"
    if isinstance(payload, dict):
        return f"{len(payload)} fields"
    return payload


def _non_empty_string(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _basename(value: Any) -> str | None:
    text = _non_empty_string(value)
    return PurePosixPath(text.replace("\\", "/")).name if text else None


def _normalized_sha256(value: Any) -> str | None:
    text = _non_empty_string(value)
    if text is None or len(text) != 64:
        return None
    lowered = text.lower()
    return lowered if all(character in "0123456789abcdef" for character in lowered) else None


def _warn(warnings: list[str], message: str) -> None:
    if message not in warnings:
        warnings.append(message)
