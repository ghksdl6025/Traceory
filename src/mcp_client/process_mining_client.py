from __future__ import annotations

import asyncio
import json
import os
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

DEFAULT_MCP_SERVER_URL = os.getenv("PROCESS_MCP_SERVER_URL", "http://localhost:8000/mcp")


def _timeout_from_env(name: str, default: float) -> float:
    try:
        return max(0.1, float(os.getenv(name, str(default))))
    except ValueError:
        return default


DEFAULT_MCP_CONNECT_TIMEOUT_SECONDS = _timeout_from_env("PROCESS_MCP_CONNECT_TIMEOUT_SECONDS", 5)
DEFAULT_MCP_TOOL_TIMEOUT_SECONDS = _timeout_from_env("PROCESS_MCP_TOOL_TIMEOUT_SECONDS", 10)


def unwrap_mcp_result(value: Any) -> Any:
    """
    FastMCP often wraps Python return values as {'result': ...}.
    For the rest of our pipeline, we want the actual payload.
    """
    if isinstance(value, dict) and len(value) == 1 and "result" in value:
        return value["result"]

    return value

class ProcessMiningMCPClient:
    """
    Small deterministic MCP client for the process mining MCP server.

    This client is used by deterministic orchestration code, not directly by the LLM.
    """

    def __init__(
        self,
        server_url: str = DEFAULT_MCP_SERVER_URL,
        *,
        connect_timeout_seconds: float = DEFAULT_MCP_CONNECT_TIMEOUT_SECONDS,
        tool_timeout_seconds: float = DEFAULT_MCP_TOOL_TIMEOUT_SECONDS,
    ) -> None:
        self.server_url = server_url
        self.connect_timeout_seconds = max(0.1, connect_timeout_seconds)
        self.tool_timeout_seconds = max(0.1, tool_timeout_seconds)
        self._exit_stack = AsyncExitStack()
        self.session: ClientSession | None = None

    async def __aenter__(self) -> "ProcessMiningMCPClient":
        try:
            async with asyncio.timeout(self.connect_timeout_seconds):
                read_stream, write_stream, _ = await self._exit_stack.enter_async_context(
                    streamable_http_client(self.server_url)
                )
                self.session = await self._exit_stack.enter_async_context(
                    ClientSession(read_stream, write_stream)
                )
                await self.session.initialize()
                return self
        except BaseException:
            try:
                async with asyncio.timeout(self.connect_timeout_seconds):
                    await self._exit_stack.aclose()
            except BaseException:
                pass
            raise
    
    async def __aexit__(self, exc_type, exc, tb) -> None:
        async with asyncio.timeout(self.connect_timeout_seconds):
            await self._exit_stack.aclose()
    
    async def _call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        """Call one MCP tool and unwrap FastMCP response variants."""
        if self.session is None:
            raise RuntimeError("MCP client session is not initialized.")

        async with asyncio.timeout(self.tool_timeout_seconds):
            result = await self.session.call_tool(name, arguments)

        # Newer MCP/FastMCP versions may expose structured content.
        structured = getattr(result, "structuredContent", None)
        if structured is None:
            structured = getattr(result, "structured_content", None)

        if structured is not None:
            return unwrap_mcp_result(structured)
        
        # Fallback: parse text content.
        if result.content:
            first = result.content[0]
            text = getattr(first, "text", None)

            if text is not None:
                try:
                    parsed = json.loads(text)
                    return unwrap_mcp_result(parsed)
                except json.JSONDecodeError:
                    return text

            # Last fallback for non-text content.
            if hasattr(first, "model_dump"):
                return first.model_dump()
            
        return None
    
    async def list_tools(self) -> list[str]:
        if self.session is None:
            raise RuntimeError("MCP client session is not initialized.")
        
        async with asyncio.timeout(self.tool_timeout_seconds):
            tools = await self.session.list_tools()
        return [tool.name for tool in tools.tools]
    
    async def find_transitions(self, keyword: str, event_log_path: str | None = None) -> Any:
        arguments = {"keyword": keyword}
        if event_log_path is not None:
            arguments["event_log_path"] = event_log_path
        return await self._call_tool("find_transitions", arguments)
    
    async def get_average_waiting_times(self, event_log_path: str | None = None) -> Any:
        arguments = {}
        if event_log_path is not None:
            arguments["event_log_path"] = event_log_path
        return await self._call_tool("get_average_waiting_times", arguments)

    async def detect_rework_loops(self, event_log_path: str | None = None) -> Any:
        arguments = {}
        if event_log_path is not None:
            arguments["event_log_path"] = event_log_path
        return await self._call_tool("detect_rework_loops", arguments)

    async def get_activity_statistics(self, event_log_path: str | None = None) -> Any:
        arguments = {}
        if event_log_path is not None:
            arguments["event_log_path"] = event_log_path
        return await self._call_tool("get_activity_statistics", arguments)
    
    async def get_transition_waiting_times(
        self,
        from_activity: str,
        to_activity: str,
        event_log_path: str | None = None,
    ) -> Any:
        arguments = {"from_activity": from_activity, "to_activity": to_activity}
        if event_log_path is not None:
            arguments["event_log_path"] = event_log_path
        return await self._call_tool(
            "get_transition_waiting_times",
            arguments,
        )
    
    async def get_case_durations(self, event_log_path: str | None = None) -> Any:
        arguments = {}
        if event_log_path is not None:
            arguments["event_log_path"] = event_log_path
        return await self._call_tool("get_case_durations", arguments)
    
    async def retrieve_process_policy(
        self,
        query: str,
        top_k: int = 3,
        documentation_path: str | None = None,
    ) -> Any:
        arguments = {"query": query, "top_k": top_k}
        if documentation_path:
            arguments["documentation_path"] = documentation_path
        return await self._call_tool(
            "retrieve_process_policy", arguments
        )
