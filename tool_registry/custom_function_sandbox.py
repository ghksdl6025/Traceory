from __future__ import annotations

import time
from typing import Any

from tool_registry.custom_function_schemas import (
    CustomFunctionLifecycleStatus,
    CustomFunctionSandboxResult,
    GeneratedCustomFunction,
)


SAFE_BUILTINS = {
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "isinstance": isinstance,
    "iter": iter,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "next": next,
    "range": range,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "Exception": Exception,
    "ValueError": ValueError,
}
SAMPLE_EVENT_LOG = [
    {"case_id": "1", "activity": "Receive Order", "timestamp": "2024-01-01T09:00:00"},
    {"case_id": "1", "activity": "Approve Order", "timestamp": "2024-01-01T10:00:00"},
    {"case_id": "1", "activity": "Approve Order", "timestamp": "2024-01-01T11:00:00"},
    {"case_id": "2", "activity": "Receive Order", "timestamp": "2024-01-02T09:00:00"},
    {"case_id": "2", "activity": "Ship Order", "timestamp": "2024-01-02T13:00:00"},
]


def run_generated_function_sandbox(
    generated: GeneratedCustomFunction,
    *,
    sample_event_log: list[dict[str, Any]] | None = None,
    timeout_seconds: float = 2.0,
    max_output_chars: int = 20_000,
) -> CustomFunctionSandboxResult:
    """Run generated tests and one sample call in a restricted namespace."""

    started = time.perf_counter()
    try:
        namespace = _namespace(generated.allowed_imports)
        exec(generated.generated_code, namespace)
        function = _wrap_generated_function(namespace[generated.entry_function_name])
        event_log = sample_event_log or SAMPLE_EVENT_LOG

        test_results: list[dict[str, Any]] = []
        for test in generated.generated_tests:
            test_namespace = dict(namespace)
            test_namespace["sample_event_log"] = event_log
            exec(test.test_code, test_namespace)
            for name, value in test_namespace.items():
                if name.startswith("test_") and callable(value):
                    value()
                    test_results.append({"name": name, "status": "passed"})
                    _check_timeout(started, timeout_seconds)

        output = function(event_log)
        output_text = repr(output)
        if len(output_text) > max_output_chars:
            raise ValueError("Generated function output exceeds size limit.")

        return CustomFunctionSandboxResult(
            status=CustomFunctionLifecycleStatus.SANDBOX_TEST_PASSED,
            passed=True,
            test_results=test_results,
            output_preview=output,
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
    except Exception as exc:
        return CustomFunctionSandboxResult(
            status=CustomFunctionLifecycleStatus.SANDBOX_TEST_FAILED,
            passed=False,
            error=str(exc),
            duration_ms=int((time.perf_counter() - started) * 1000),
        )


def load_generated_function(generated: GeneratedCustomFunction):
    namespace = _namespace(generated.allowed_imports)
    exec(generated.generated_code, namespace)
    return _wrap_generated_function(namespace[generated.entry_function_name])


def _wrap_generated_function(function):
    def wrapper(event_log: list[dict[str, Any]]):
        try:
            return function(event_log)
        except TypeError as exc:
            if "params" not in str(exc):
                raise
            return function(event_log, {})

    return wrapper


def _namespace(allowed_imports: list[str]) -> dict[str, Any]:
    return {
        "__builtins__": {
            **SAFE_BUILTINS,
            "__import__": _safe_import(set(allowed_imports)),
        }
    }


def _safe_import(allowed_imports: set[str]):
    def import_module(name, globals=None, locals=None, fromlist=(), level=0):
        root_name = name.split(".", 1)[0]
        if root_name not in allowed_imports:
            raise ImportError(f"Import is not allowed: {name}")
        return __import__(name, globals, locals, fromlist, level)

    return import_module


def _check_timeout(started: float, timeout_seconds: float) -> None:
    if time.perf_counter() - started > timeout_seconds:
        raise TimeoutError("Generated function sandbox timed out.")
