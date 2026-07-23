from typing import Any, Callable

from tool_registry.custom_function_sandbox import run_generated_function_isolated
from tool_registry.custom_function_schemas import (
    CustomAnalysisExecutionResult,
    CustomFunctionLifecycleStatus,
    CustomFunctionSandboxResult,
    CustomFunctionValidationReport,
    RegisteredCustomAnalysisTool,
)


class CustomAnalysisRegistry:
    """Separate registry for generated read-only event-log analysis functions."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredCustomAnalysisTool] = {}
        self._handlers: dict[str, Callable[[list[dict[str, Any]]], Any]] = {}
        self.audit_events: list[dict[str, Any]] = []

    def register(
        self,
        tool: RegisteredCustomAnalysisTool,
        handler: Callable[[list[dict[str, Any]]], Any],
        *,
        validation_report: CustomFunctionValidationReport,
        sandbox_result: CustomFunctionSandboxResult,
    ) -> None:
        if not validation_report.is_valid:
            raise ValueError("Static validation must pass before registration.")
        if not sandbox_result.passed:
            raise ValueError("Sandbox tests must pass before registration.")
        if not tool.registered_readonly or tool.business_action_capable:
            raise ValueError("Only read-only non-business-action tools are allowed.")
        if tool.modifies_event_log or tool.network_access_required or tool.file_write_required:
            raise ValueError("Custom tools must not mutate logs, use network, or write files.")
        if tool.name in self._tools:
            raise ValueError(f"Custom tool already registered: {tool.name}")
        if not hasattr(handler, "generated"):
            raise ValueError("Custom tools must be registered from generated function metadata.")

        self._tools[tool.name] = tool
        self._handlers[tool.name] = handler
        self.audit_events.append({"activity": "registered_readonly", "tool_name": tool.name})

    def list_tools(self) -> list[RegisteredCustomAnalysisTool]:
        return [tool for tool in self._tools.values() if tool.is_enabled]

    def get_spec(self, name: str) -> RegisteredCustomAnalysisTool:
        if name not in self._tools:
            raise KeyError(f"Unknown custom tool: {name}")
        return self._tools[name]

    def call_tool(
        self,
        name: str,
        event_log: list[dict[str, Any]],
        *,
        timeout_seconds: float = 10.0,
        max_output_chars: int = 20_000,
    ) -> CustomAnalysisExecutionResult:
        if name not in self._tools or not self._tools[name].is_enabled:
            return CustomAnalysisExecutionResult(
                proposal_id="unknown",
                tool_name=name,
                status=CustomFunctionLifecycleStatus.EXECUTION_FAILED,
                error=f"Custom tool is not registered or is disabled: {name}",
            )
        isolated_result = run_generated_function_isolated(
            self._handlers[name].generated,
            event_log=event_log,
            run_tests=False,
            timeout_seconds=timeout_seconds,
            max_output_chars=max_output_chars,
        )
        if isolated_result["passed"]:
            self.audit_events.append({"activity": "executed_once", "tool_name": name})
            return CustomAnalysisExecutionResult(
                proposal_id=self._tools[name].proposal_id,
                tool_name=name,
                status=CustomFunctionLifecycleStatus.EXECUTED_AS_EVENT_LOG_EVIDENCE,
                execution_result=isolated_result["output"],
                duration_ms=isolated_result["duration_ms"],
                output_summary=isolated_result["output_summary"],
                output_size_chars=isolated_result["output_size_chars"],
                executed_once=True,
            )
        self.audit_events.append(
            {
                "activity": "execution_failed",
                "tool_name": name,
                "status": "failed",
                "duration_ms": isolated_result["duration_ms"],
                "timed_out": isolated_result["timed_out"],
                "error": isolated_result["error"],
                "output_summary": isolated_result["output_summary"],
            }
        )
        return CustomAnalysisExecutionResult(
            proposal_id=self._tools[name].proposal_id,
            tool_name=name,
            status=CustomFunctionLifecycleStatus.EXECUTION_FAILED,
            error=isolated_result["error"],
            duration_ms=isolated_result["duration_ms"],
            timed_out=isolated_result["timed_out"],
            output_summary=isolated_result["output_summary"],
            output_size_chars=isolated_result["output_size_chars"],
        )

    def disable(self, name: str) -> None:
        tool = self.get_spec(name)
        self._tools[name] = tool.model_copy(update={"is_enabled": False})
        self.audit_events.append({"activity": "disabled", "tool_name": name})
