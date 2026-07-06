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
