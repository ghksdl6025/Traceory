import hashlib
import json
import re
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
        artifact_dir = _safe_artifact_dir(self.root, proposal_id)
        artifact_dir.mkdir(parents=True, exist_ok=True)
        metadata = {
            **metadata,
            "proposal_id": proposal_id,
            "validation_status": validation_report.status.value if validation_report else None,
            "sandbox_status": sandbox_result.status.value if sandbox_result else None,
            "registration_status": registration.registration_status.value if registration else None,
            "execution_status": execution_result.status.value if execution_result else None,
            "auto_registered_readonly": bool(registration and registration.auto_registered),
            "production_executed": False,
        }

        paths: dict[str, str | None] = {
            "metadata_path": str(_write_json(artifact_dir / "metadata.json", metadata)),
            "implementation_path": None,
            "tests_path": None,
            "validation_report_path": None,
            "sandbox_result_path": None,
            "registration_record_path": None,
            "execution_result_path": None,
            "implementation_sha256": None,
            "tests_sha256": None,
        }
        if generated:
            tests_text = "\n\n".join(test.test_code for test in generated.generated_tests)
            paths["implementation_path"] = str(
                _write_text(artifact_dir / "implementation.py", generated.generated_code)
            )
            paths["tests_path"] = str(
                _write_text(artifact_dir / "tests.py", tests_text)
            )
            paths["implementation_sha256"] = _sha256(generated.generated_code)
            paths["tests_sha256"] = _sha256(tests_text)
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


def _safe_artifact_dir(root: Path, proposal_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", proposal_id):
        raise ValueError("Invalid proposal_id for custom function artifact path.")
    root_resolved = root.resolve()
    artifact_dir = (root_resolved / proposal_id).resolve()
    if root_resolved != artifact_dir and root_resolved not in artifact_dir.parents:
        raise ValueError("Custom function artifact path escapes the configured root.")
    return artifact_dir


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
