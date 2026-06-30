import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from legacy.single_agent.process_graph import process_graph
from legacy.single_agent.execution_logger import _to_jsonable

BASELINE_FILE = PROJECT_ROOT / "tests" / "baseline_questions.json"
RESULT_FILE = PROJECT_ROOT / "logs"/"baseline_results.jsonl"

def _get_attr_or_key(obj: Any, name: str) -> Any:
    if obj is None:
        return None
    
    if isinstance(obj, dict):
        return obj.get(name)
    
    return getattr(obj, name, None)

def evaluate_policy(actual_policy: Any, expected_policy: dict[str, bool]) -> dict[str, Any]:
    checks = {}

    for key, expected_value in expected_policy.items():
        actual_value = _get_attr_or_key(actual_policy, key)

    checks[key] = {
        "expected": expected_value,
        "actual": actual_value,
        "passed": actual_value == expected_value
    }

    passed = all(item["passed"] for item in checks.values())

    return {
        "passed": passed,
        "checks": checks
    }

def evaluate_answer_status(answer: Any, expected_status: str) -> dict[str, Any]:
    actual_status = _get_attr_or_key(answer, "status")

    return {
        "expected": expected_status,
        "actual": actual_status,
        "passed": actual_status == expected_status
    }

async def run_one_case(test_case: dict[str, Any]) -> dict[str, Any]:
    question = test_case["question"]

    final_state = await process_graph.ainvoke({
        "user_input": question,
        "conversation": []
    })

    actual_policy = final_state.get("policy")
    answer = final_state.get("answer")

    policy_eval = evaluate_policy(
        actual_policy=actual_policy,
        expected_policy=test_case.get("expected_policy", {})
    )

    status_eval = evaluate_answer_status(
        answer=answer,
        expected_status=test_case.get("expected_status")
    )

    overall_passed = policy_eval["passed"] and status_eval["passed"]

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "id": test_case["id"],
        "question": question,
        "overall_passed": overall_passed,
        "policy_eval": policy_eval,
        "status_eval": status_eval,
        "actual_policy": _to_jsonable(actual_policy),
        "answer": _to_jsonable(answer)
    }

async def main() -> None:
    RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with BASELINE_FILE.open("r", encoding="utf-8") as f:
        test_cases = json.load(f)
    
    results = []

    for test_case in test_cases:
        print(f"\n[eval] Running {test_case['id']}: {test_case['question']}")

        try:
            result = await run_one_case(test_case)
        except Exception as e:
            result = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "id": test_case["id"],
                "question": test_case["question"],
                "overall_passed": False,
                "error": str(e)
            }
        results.append(result)
    
        with RESULT_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
        
        status = "PASS" if result.get("overall_passed") else "FAIL"
        print(f"[eval] {test_case['id']} -> {status}")
    
    passed_count = sum(1 for r in results if r.get("overall_passed"))
    total_count = len(results)

    print("\n========================================")
    print("Baseline evaluation finished")
    print(f"Passed: {passed_count}/{total_count}")
    print(f"Results saved to {RESULT_FILE}")
    print("========================================")

if __name__ == "__main__":
    asyncio.run(main())
