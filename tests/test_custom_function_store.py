import json

import pytest

from tests.test_custom_function_validator import make_generated
from tool_registry.custom_function_sandbox import run_generated_function_sandbox
from tool_registry.custom_function_store import CustomFunctionArtifactStore
from tool_registry.custom_function_validator import validate_generated_custom_function


def test_custom_function_artifacts_are_stored_under_proposal_dir(tmp_path):
    generated = make_generated()
    validation = validate_generated_custom_function(generated)
    sandbox = run_generated_function_sandbox(generated)

    artifact = CustomFunctionArtifactStore(tmp_path).store(
        proposal_id="proposal-1",
        metadata={"proposal_id": "proposal-1"},
        generated=generated,
        validation_report=validation,
        sandbox_result=sandbox,
    )

    assert artifact.artifact_dir.endswith("proposal-1")
    assert (tmp_path / "proposal-1" / "metadata.json").exists()
    assert (tmp_path / "proposal-1" / "implementation.py").exists()
    assert (tmp_path / "proposal-1" / "tests.py").exists()
    assert (tmp_path / "proposal-1" / "validation_report.json").exists()
    assert (tmp_path / "proposal-1" / "sandbox_result.json").exists()
    assert artifact.implementation_sha256
    assert artifact.tests_sha256
    metadata = json.loads((tmp_path / "proposal-1" / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["proposal_id"] == "proposal-1"
    assert metadata["validation_status"] == "static_validation_passed"
    assert metadata["sandbox_status"] == "sandbox_test_passed"
    assert metadata["production_executed"] is False
    assert artifact.execution_result_path is None


def test_custom_function_store_rejects_path_traversal(tmp_path):
    with pytest.raises(ValueError):
        CustomFunctionArtifactStore(tmp_path).store(
            proposal_id="../escape",
            metadata={"proposal_id": "../escape"},
        )


def test_failed_validation_artifacts_are_stored_for_audit(tmp_path):
    generated = make_generated(generated_tests=[])
    validation = validate_generated_custom_function(generated)

    artifact = CustomFunctionArtifactStore(tmp_path).store(
        proposal_id="proposal-2",
        metadata={"proposal_id": "proposal-2"},
        generated=generated,
        validation_report=validation,
    )

    assert artifact.status.value == "static_validation_failed"
    assert (tmp_path / "proposal-2" / "implementation.py").exists()
    assert (tmp_path / "proposal-2" / "validation_report.json").exists()
    assert artifact.sandbox_result_path is None
