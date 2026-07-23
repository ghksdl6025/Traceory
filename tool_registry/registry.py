from collections.abc import Callable
from typing import Any

from tool_registry.schemas import ToolCallRecord, ToolSpec


class ToolRegistry:
    """Controlled registry for backend tool dispatch.

    The registry only executes explicitly registered Python handlers.
    It does not load user-provided code and does not resolve arbitrary names.
    """

    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}
        self._handlers: dict[str, Callable[..., Any]] = {}

    def register(self, spec: ToolSpec, handler: Callable[..., Any]) -> None:
        """Register a controlled backend tool."""

        if spec.name in self._specs:
            raise ValueError(f"Tool already registered: {spec.name}")

        self._specs[spec.name] = spec
        self._handlers[spec.name] = handler

    def list_tools(self, include_disabled: bool = False) -> list[ToolSpec]:
        """List registered tool specs."""

        specs = list(self._specs.values())

        if include_disabled:
            return specs

        return [spec for spec in specs if spec.is_enabled]

    def get_spec(self, name: str) -> ToolSpec:
        """Return one tool spec by name."""

        if name not in self._specs:
            raise KeyError(f"Unknown registered tool: {name}")

        return self._specs[name]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> ToolCallRecord:
        """Call a registered tool by name.

        Unknown or disabled tools are rejected instead of executed.
        """

        safe_arguments = arguments or {}

        if name not in self._specs:
            return ToolCallRecord(
                tool_name=name,
                arguments=safe_arguments,
                status="rejected",
                error=f"Tool is not registered: {name}",
            )

        spec = self._specs[name]

        if not spec.is_enabled:
            return ToolCallRecord(
                tool_name=name,
                arguments=safe_arguments,
                status="rejected",
                error=f"Tool is disabled: {name}",
            )

        try:
            handler = self._handlers[name]
            result = handler(**safe_arguments)

            return ToolCallRecord(
                tool_name=name,
                arguments=safe_arguments,
                status="succeeded",
                result=result,
            )

        except Exception as exc:
            return ToolCallRecord(
                tool_name=name,
                arguments=safe_arguments,
                status="failed",
                error=str(exc),
            )