from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import asyncio
import json

from orchestration.process_improvement_entrypoint import run_process_improvement_entrypoint

async def main() -> None:
    questions = [
        "I only want the policy perspective on shipment delays.",
        "Only review the compliance risk of this proposed shipment follow-up action.",
        "Route this to the action planner: create a follow-up task proposal for delayed shipments.",
        "Which transition seems to be the biggest bottleneck?",
        (
            "The shipment step seems delayed. "
            "What should I check, and can I trigger a follow-up action?"
        ),
    ]

    for question in questions:
        print("\n" + "=" *80)
        print("QUESTION")
        print("=" *80)
        print(question)

        result = await run_process_improvement_entrypoint(question=question, interactive_approval=True)

        print("\n" + "=" *80)
        print("ENTRYPOINT RESULT")
        print("=" *80)
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

if __name__ == "__main__":
    asyncio.run(main())