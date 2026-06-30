from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import asyncio
import json
from typing import Any

from agents import Runner

from pi_agents.handoff_agents import triage_handoff_agent

def to_jsonable(obj: Any) -> Any:
    if obj is None:
        return None

    if isinstance(obj, type):
        return str(obj)
    
    if isinstance(obj, dict):
        return {key: to_jsonable(value) for key, value in obj.items()}

    if isinstance(obj, list):
        return [to_jsonable(item) for item in obj]
    
    if isinstance(obj, tuple):
        return [to_jsonable(item) for item in obj]

    if hasattr(obj, "model_dump"):
        return to_jsonable(obj.model_dump())

    if hasattr(obj, "dict"):
        return to_jsonable(obj.dict())

    if hasattr(obj, "__dict__"):
        return {
            key: to_jsonable(value)
            for key, value in vars(obj).items()
            if not key.startswith("_")
        }

    return obj

async def run_question(question: str) -> None:
    print("\n" + "=" * 80)
    print("QUESTION")
    print("=" * 80)
    print(question)

    result = await Runner.run(
        triage_handoff_agent,
        input=question,
        max_turns=6,
    )

    print("\n" + "=" * 80)
    print("FINAL OUTPUT")
    print("=" * 80)
    print(json.dumps(to_jsonable(result.final_output), indent=2, ensure_ascii=False, default=str))

    # print("\n" + "=" * 80)
    # print("NEW ITEMS / ROUTING TRACE")
    # print("=" * 80)

    # for item in result.new_items:
    #     print(type(item).__name__, to_jsonable(item))


async def main():
    questions = [
        "I only want the policy perspective on shipment delays.",
        "Only review the compliance risk of this proposed shipment follow-up action.",
        "Route this to the action planner: create a follow-up task proposal for delayed shipments.",
        "Which transition seems to be the biggest bottleneck?",
        "The shipment step seems delayed. What should I check, and can I trigger a follow-up action?",
    ]

    for question in questions:
        await run_question(question)


if __name__ == "__main__":
    asyncio.run(main())