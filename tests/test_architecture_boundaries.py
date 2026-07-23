from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SOURCE_ROOT))


CORE_DIRS = [
    "orchestration",
    "pi_agents",
    "pi_schemas",
    "tool_registry",
    "tools",
    "web_evidence",
]


def iter_python_files(directory: str):
    root = SOURCE_ROOT / directory
    if not root.exists():
        return

    yield from root.rglob("*.py")


def test_core_modules_do_not_import_from_scripts():
    offenders: list[str] = []

    forbidden_patterns = [
        "from scripts.",
        "import scripts.",
        "from scripts import",
    ]

    for directory in CORE_DIRS:
        for path in iter_python_files(directory):
            text = path.read_text(encoding="utf-8")

            for pattern in forbidden_patterns:
                if pattern in text:
                    offenders.append(str(path.relative_to(SOURCE_ROOT)))

    assert offenders == []


def test_agent_modules_do_not_define_pydantic_schemas():
    offenders: list[str] = []

    for path in iter_python_files("pi_agents"):
        text = path.read_text(encoding="utf-8")

        if "BaseModel" in text or "Field(" in text:
            offenders.append(str(path.relative_to(SOURCE_ROOT)))

    assert offenders == []


def test_schema_modules_do_not_import_agents():
    offenders: list[str] = []

    forbidden_patterns = [
        "from agents",
        "from pi_agents",
        "import pi_agents",
    ]

    for path in iter_python_files("pi_schemas"):
        text = path.read_text(encoding="utf-8")

        for pattern in forbidden_patterns:
            if pattern in text:
                offenders.append(str(path.relative_to(SOURCE_ROOT)))

    assert offenders == []


def test_tool_gap_uses_agent_facing_draft_not_backend_spec():
    multi_agent_schema = SOURCE_ROOT / "pi_schemas" / "multi_agent.py"
    text = multi_agent_schema.read_text(encoding="utf-8")

    start = text.index("class ToolGapAssessment")
    end = text.index("class WebEvidenceRequest")
    tool_gap_block = text[start:end]

    assert "proposed_tool_draft" in tool_gap_block
    assert "proposed_tool_spec" not in tool_gap_block
    assert "ProposedAnalysisToolSpec" not in tool_gap_block
    
def test_web_evidence_uses_proof_as_canonical_field():
    web_schema = SOURCE_ROOT / "web_evidence" / "schemas.py"
    text = web_schema.read_text(encoding="utf-8")

    assert "proof" in text
    assert "provenance" not in text


def test_multi_agent_runtime_collects_process_evidence_through_evidence_collector():
    graph = (SOURCE_ROOT / "orchestration" / "multi_agent_graph.py").read_text(
        encoding="utf-8"
    )
    collector = (SOURCE_ROOT / "orchestration" / "evidence_collector.py").read_text(
        encoding="utf-8"
    )

    assert "from orchestration.evidence_collector import collect_evidence" in graph
    assert "await collect_evidence(" in graph
    assert "event_log_path=event_log_path" in graph
    assert "ProcessMiningMCPClient" in collector
    assert "client.get_average_waiting_times(" in collector
    assert "event_log_path=event_log_path" in collector


def test_runtime_uses_constrained_head_planner_instead_of_keyword_routing():
    flow = (SOURCE_ROOT / "orchestration" / "process_improvement_flow.py").read_text(
        encoding="utf-8"
    )
    graph = (SOURCE_ROOT / "orchestration" / "multi_agent_graph.py").read_text(
        encoding="utf-8"
    )
    runtime_service = (
        SOURCE_ROOT / "process_app" / "services" / "runtime_service.py"
    ).read_text(encoding="utf-8")

    assert "await run_analysis_planner(" in flow
    assert "infer_required_evidence" not in graph
    assert "create_tool_plan" not in graph
    assert "WEB_EVIDENCE_KEYWORDS" not in runtime_service
