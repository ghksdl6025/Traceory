import asyncio

from agents import Agent, Runner
from agents.mcp import MCPServerStreamableHttp

async def main() -> None:
    async with MCPServerStreamableHttp(
        name="process-mining",
        params={
            "url": "http://localhost:8000/mcp",
            "timeout": 10
        },
        cache_tools_list=True,
        max_retry_attempts=3
    ) as server:
        agent = Agent(
            name = "MCP Process Mining Test Agent",
            instructions=(
                "You are testing MCP tools."
                "Use the available process mining tools to answer the question."
                "Do not invent evidence."
            ),
            mcp_servers=[server]
        )

        result = await Runner.run(
            agent,
            "Which transition seems to be the biggest bottleneck?"
        )

        print(result.final_output)

if __name__ == "__main__":
    asyncio.run(main())