import asyncio
import json
import os

from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from mcp_client.process_mining_client import ProcessMiningMCPClient
from orchestration.evidence_collector import MCP_SERVER_URL


async def main():
    async with ProcessMiningMCPClient(MCP_SERVER_URL) as client:
        approval = await client.create_approval_request(
            trace_id="trace_mcp_test_001",
            user_input="The shipment step seems delayed. Can I trigger a follow-up action?",
            proposed_action={
                "action_type": "create_follow_up_task",
                "action_description": "Create a follow-up task for delayed shipment cases.",
                "target_object": "delayed_shipment_cases",
                "required_inputs": ["shipment_id", "delay_reason"],
                "execution_mode": "requires_human_approval",
                "reason": "Operational follow-up requires approval.",
            },
            risk_assessment={
                "personal_data_involved": False,
                "customer_or_order_data_exposed": True,
                "permission_required": True,
                "human_approval_required": True,
                "audit_log_required": True,
                "risk_level": "medium",
                "risk_flags": ["approval_required", "audit_log_required"],
                "reason": "Order/shipment data may be exposed.",
            },
        )

        print("\nAPPROVAL CREATED")
        print(json.dumps(approval, indent=2, ensure_ascii=False))

        approval_id = approval["approval_id"]

        decision = await client.record_approval_decision(
            approval_id=approval_id,
            approved=True,
            reason="Approved via MCP tool test.",
        )

        print("\nAPPROVAL DECIDED")
        print(json.dumps(decision, indent=2, ensure_ascii=False))

        execution = await client.simulate_action_execution(
            approval_id=approval_id,
        )

        print("\nSIMULATED EXECUTION")
        print(json.dumps(execution, indent=2, ensure_ascii=False))

        assert execution["status"] == "simulated_completed"
        assert execution["real_execution_performed"] is False


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_MCP_INTEGRATION") != "1",
    reason="manual MCP smoke test; run with RUN_MCP_INTEGRATION=1",
)
async def test_mcp_approval_tool_smoke():
    await main()


if __name__ == "__main__":
    asyncio.run(main())
