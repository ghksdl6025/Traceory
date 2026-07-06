import json
from pathlib import Path

from pydantic import BaseModel

from tool_registry.custom_function_schemas import (
    CustomAnalysisExecutionResult,
    CustomFunctionLifecycleStatus,
    CustomFunctionSandboxResult,
    CustomFunctionValidationReport,
    GeneratedCustomFunction,
    RegisteredCustomAnalysisTool,
    StoredCustomFunctionArtifact,
)


class CustomFunctionArtifactStore:
    def __init__(self, root: str | Path = "logs/custom_functions") -> None:
        self.root = Path(root)

    def store(
        self,
        *,
        proposal_id: str,
        metadata: dict,
        generated: GeneratedCustomFunction | None = None,
        validation_report: CustomFunctionValidationReport | None = None,
        sandbox_result: CustomFunctionSandboxResult | None = None,
        registration: RegisteredCustomAnalysisTool | None = None,
        execution_result: CustomAnalysisExecutionResult | None = None,
    ) -> StoredCustomFunctionArtifact:
        artifact_dir = self.root / proposal_id
        artifact_dir.mkdir(parents=True, exist_ok=True)

        paths: dict[str, str | None] = {
            "metadata_path": str(_write_json(artifact_dir / "metadata.json", metadata)),
            "implementation_path": None,
            "tests_path": None,
            "validation_report_path": None,
            "sandbox_result_path": None,
            "registration_record_path": None,
            "execution_result_path": None,
        }
        if generated:
            paths["implementation_path"] = str(
                _write_text(artifact_dir / "implementation.py", generated.generated_code)
            )
            paths["tests_path"] = str(
                _write_text(
                    artifact_dir / "tests.py",
                    "\n\n".join(test.test_code for test in generated.generated_tests),
                )
            )
        if validation_report:
            paths["validation_report_path"] = str(
                _write_model(artifact_dir / "validation_report.json", validation_report)
            )
        if sandbox_result:
            paths["sandbox_result_path"] = str(
                _write_model(artifact_dir / "sandbox_result.json", sandbox_result)
            )
        if registration:
            paths["registration_record_path"] = str(
                _write_model(artifact_dir / "registration_record.json", registration)
            )
        if execution_result:
            paths["execution_result_path"] = str(
                _write_model(artifact_dir / "execution_result.json", execution_result)
            )

        return StoredCustomFunctionArtifact(
            proposal_id=proposal_id,
            artifact_dir=str(artifact_dir),
            status=_status(validation_report, sandbox_result, registration, execution_result),
            **paths,
        )


def _status(
    validation_report: CustomFunctionValidationReport | None,
    sandbox_result: CustomFunctionSandboxResult | None,
    registration: RegisteredCustomAnalysisTool | None,
    execution_result: CustomAnalysisExecutionResult | None,
) -> CustomFunctionLifecycleStatus:
    if execution_result:
        return execution_result.status
    if registration:
        return registration.registration_status
    if sandbox_result:
        return sandbox_result.status
    if validation_report:
        return validation_report.status
    return CustomFunctionLifecycleStatus.PROPOSED


def _write_text(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _write_json(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path


def _write_model(path: Path, model: BaseModel) -> Path:
    return _write_json(path, model.model_dump(mode="json"))
