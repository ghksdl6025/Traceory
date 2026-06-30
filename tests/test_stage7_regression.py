import json
import os
import pytest
from pathlib import Path
import sys
from dataclasses import asdict, is_dataclass

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from legacy.single_agent.process_graph import process_graph


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_MCP_INTEGRATION") != "1",
    reason="requires local MCP server; run with RUN_MCP_INTEGRATION=1",
)


def to_dict(obj):
    if obj is None:
        return {}

    if isinstance(obj, dict):
        return {
            key: to_dict(value)
            for key, value in obj.items()
        }

    if isinstance(obj, list):
        return [to_dict(item) for item in obj]

    if isinstance(obj, tuple):
        return tuple(to_dict(item) for item in obj)

    # Pydantic v2
    if hasattr(obj, "model_dump"):
        return to_dict(obj.model_dump())

    # Pydantic v1
    if hasattr(obj, "dict"):
        return to_dict(obj.dict())

    # dataclass
    if is_dataclass(obj):
        return to_dict(asdict(obj))

    # namedtuple
    if hasattr(obj, "_asdict"):
        return to_dict(obj._asdict())

    # normal Python class
    if hasattr(obj, "__dict__"):
        return {
            key: to_dict(value)
            for key, value in vars(obj).items()
            if not key.startswith("_")
        }

    return obj


def get_state_value(state, *possible_keys):
    for key in possible_keys:
        if key in state:
            return state[key]
    return None


@pytest.fixture
def regression_cases():
    path = Path("tests/regression_cases.json")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.asyncio
@pytest.mark.parametrize("case_index", [0, 1])
async def test_stage7_regression(regression_cases, case_index):
    case = regression_cases[case_index]

    final_state = await process_graph.ainvoke(
        {
            "user_input": case["question"],
            "conversation": [],
        }
    )

    policy = get_state_value(
        final_state,
        "policy",
        "evidence_policy",
        "inferred_policy",
    )
    policy = to_dict(policy)

    collected_evidence = get_state_value(
        final_state,
        "collected_evidence",
        "evidence",
    )
    collected_evidence = to_dict(collected_evidence)

    answer = get_state_value(
        final_state,
        "answer",
        "final_answer",
        "diagnosis_answer",
    )
    answer = to_dict(answer)

    # 1. Check policy route
    for key, expected_value in case["expected_policy"].items():
        assert policy.get(key) == expected_value, (
            f"{case['id']} failed policy check: "
            f"{key} expected {expected_value}, got {policy.get(key)}"
        )

    # 2. Check evidence keys
    for evidence_key in case["expected_evidence_keys"]:
        assert evidence_key in collected_evidence, (
            f"{case['id']} missing evidence key: {evidence_key}. "
            f"Available keys: {list(collected_evidence.keys())}"
        )

    # 3. Check answer exists and is structured
    assert answer is not None
    assert isinstance(answer, dict)

    # 4. Check answer contains core expected terms
    answer_text = json.dumps(answer, ensure_ascii=False)

    for expected_text in case["expected_answer_contains"]:
        assert expected_text.lower() in answer_text.lower(), (
            f"{case['id']} answer does not contain expected text: {expected_text}"
        )
