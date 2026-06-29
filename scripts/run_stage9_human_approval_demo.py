from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import asyncio

from orchestration.process_improvement_flow import (
    run_full_process_improvement_flow,
    print_full_process_improvement_result,
)


async def main():
    question = (
        "The shipment step seems delayed. "
        "What should I check, and can I trigger a follow-up action?"
    )

    result = await run_full_process_improvement_flow(
        question=question,
        interactive_approval=True,
    )

    print_full_process_improvement_result(result)


if __name__ == "__main__":
    asyncio.run(main())