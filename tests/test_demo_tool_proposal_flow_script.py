import json
import subprocess
import sys

from scripts.demo_tool_proposal_flow import run_demo_tool_proposal_flow


def test_demo_tool_proposal_flow_exports_disabled_spec_draft(tmp_path):
    result = run_demo_tool_proposal_flow(
        store_path=tmp_path / "tool_proposals.json"
    )

    draft = result["tool_spec_draft"]
    tool_spec = draft["tool_spec"]

    assert result["proposal_status"] == "approved"
    assert result["validation_report"]["is_valid"] is True
    assert result["review_count"] == 1

    assert tool_spec["name"] == "detect_rework_loops"
    assert tool_spec["is_enabled"] is False

    assert draft["handler_required"] is True
    assert draft["registration_allowed"] is False
    assert "does not execute proposed code" in result["safety_note"]


def test_demo_tool_proposal_flow_script_json_output(tmp_path):
    store_path = tmp_path / "tool_proposals.json"

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/demo_tool_proposal_flow.py",
            "--store-path",
            str(store_path),
            "--reset",
            "--json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    result = json.loads(completed.stdout)
    draft = result["tool_spec_draft"]
    tool_spec = draft["tool_spec"]

    assert result["proposal_status"] == "approved"
    assert result["validation_report"]["is_valid"] is True
    assert tool_spec["name"] == "detect_rework_loops"
    assert tool_spec["is_enabled"] is False
    assert draft["handler_required"] is True
    assert draft["registration_allowed"] is False