import asyncio

from mcp_client.process_mining_client import ProcessMiningMCPClient

async def main() -> None:
    async with ProcessMiningMCPClient("http://localhost:8000/mcp") as client:
        tools = await client.list_tools()
        print("Available MCP tools:")
        print(tools)

        print("\nAverage waiting times:")
        result = await client.get_average_waiting_times()
        print(result)

        print("\nPolicy evidence:")
        docs = await client.retrieve_process_policy("shipment delays", top_k=2)
        print(docs)

if __name__ == "__main__":
    asyncio.run(main())