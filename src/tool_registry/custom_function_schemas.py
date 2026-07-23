from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class CustomFunctionLifecycleStatus(str, Enum):
    PROPOSED = "proposed"
    GENERATION_APPROVAL_REQUIRED = "generation_approval_required"
    GENERATION_APPROVED = "generation_approved"
    IMPLEMENTATION_GENERATED = "implementation_generated"
    STATIC_VALIDATION_FAILED = "static_validation_failed"
    STATIC_VALIDATION_PASSED = "static_validation_passed"
    SANDBOX_TEST_FAILED = "sandbox_test_failed"
    SANDBOX_TEST_PASSED = "sandbox_test_passed"
    REGISTERED_READONLY = "registered_readonly"
    EXECUTION_FAILED = "execution_failed"
    EXECUTED_AS_EVENT_LOG_EVIDENCE = "executed_as_event_log_evidence"
    REJECTED = "rejected"
    DISABLED = "disabled"


class CustomFunctionGenerationRequest(BaseModel):
    proposal_id: str
    proposed_tool_name: str
    purpose: str
    user_visible_generation_plan: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class CustomFunctionGenerationApproval(BaseModel):
    proposal_id: str
    approved_by_user: bool = False
    approved_at: datetime | None = None
    decision: str = "skip"
    reason: str | None = None


class GeneratedCustomFunctionTest(BaseModel):
    name: str
    test_code: str


class GeneratedCustomFunction(BaseModel):
    proposal_id: str
    proposed_tool_name: str
    purpose: str
    generated_code: str
    generated_tests: list[GeneratedCustomFunctionTest] = Field(default_factory=list)
    entry_function_name: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    allowed_imports: list[str] = Field(
        default_factory=lambda: [
            "collections",
            "statistics",
            "math",
            "datetime",
            "typing",
            "itertools",
        ]
    )
    disallowed_operations: list[str] = Field(default_factory=list)
    user_visible_explanation: str | None = None
    executable_code_generated: bool = True
    business_action_capable: bool = False
    modifies_event_log: bool = False
    network_access_required: bool = False
    file_write_required: bool = False
    production_executed: bool = False


class CustomFunctionValidationReport(BaseModel):
    status: CustomFunctionLifecycleStatus
    is_valid: bool
    issues: list[str] = Field(default_factory=list)
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CustomFunctionSandboxResult(BaseModel):
    status: CustomFunctionLifecycleStatus
    passed: bool
    test_results: list[dict[str, Any]] = Field(default_factory=list)
    failed_tests: list[str] = Field(default_factory=list)
    output_preview: Any | None = None
    output_summary: str | None = None
    output_size_chars: int | None = None
    error: str | None = None
    duration_ms: int | None = None
    timed_out: bool = False


class RegisteredCustomAnalysisTool(BaseModel):
    proposal_id: str
    name: str
    description: str
    entry_function_name: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    registration_status: CustomFunctionLifecycleStatus = (
        CustomFunctionLifecycleStatus.REGISTERED_READONLY
    )
    auto_registered: bool = True
    registered_readonly: bool = True
    business_action_capable: bool = False
    modifies_event_log: bool = False
    network_access_required: bool = False
    file_write_required: bool = False
    production_executed: bool = False
    is_enabled: bool = True
    registered_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CustomAnalysisExecutionResult(BaseModel):
    proposal_id: str
    tool_name: str
    status: CustomFunctionLifecycleStatus
    execution_result: Any | None = None
    error: str | None = None
    duration_ms: int | None = None
    timed_out: bool = False
    output_summary: str | None = None
    output_size_chars: int | None = None
    executed_once: bool = False
    evidence_type: str = "event_log"
    validation_status: CustomFunctionLifecycleStatus | None = None
    sandbox_status: CustomFunctionLifecycleStatus | None = None
    registration_status: CustomFunctionLifecycleStatus | None = None
    registered_readonly: bool = True
    production_executed: bool = False
    business_action_executed: bool = False


class StoredCustomFunctionArtifact(BaseModel):
    proposal_id: str
    artifact_dir: str
    metadata_path: str
    implementation_path: str | None = None
    tests_path: str | None = None
    validation_report_path: str | None = None
    sandbox_result_path: str | None = None
    registration_record_path: str | None = None
    execution_result_path: str | None = None
    implementation_sha256: str | None = None
    tests_sha256: str | None = None
    status: CustomFunctionLifecycleStatus
