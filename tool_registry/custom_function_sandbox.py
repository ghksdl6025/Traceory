from __future__ import annotations

import copy
import inspect
import json
import multiprocessing
import time
from multiprocessing.connection import Connection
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
    "AssertionError": AssertionError,
    "Exception": Exception,
    "IndexError": IndexError,
    "KeyError": KeyError,
    "TypeError": TypeError,
    "ValueError": ValueError,
}
SAFE_PLATFORM_IMPORTS = {"copy"}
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
    timeout_seconds: float = 10.0,
    max_output_chars: int = 20_000,
) -> CustomFunctionSandboxResult:
    """Run generated tests and one sample call in a separate process."""

    started = time.perf_counter()
    result = run_generated_function_isolated(
        generated,
        event_log=sample_event_log or SAMPLE_EVENT_LOG,
        run_tests=True,
        timeout_seconds=timeout_seconds,
        max_output_chars=max_output_chars,
    )
    duration_ms = int((time.perf_counter() - started) * 1000)
    if result["passed"]:
        return CustomFunctionSandboxResult(
            status=CustomFunctionLifecycleStatus.SANDBOX_TEST_PASSED,
            passed=True,
            test_results=result["test_results"],
            output_preview=result["output"],
            output_summary=result["output_summary"],
            output_size_chars=result["output_size_chars"],
            duration_ms=duration_ms,
        )
    return CustomFunctionSandboxResult(
        status=CustomFunctionLifecycleStatus.SANDBOX_TEST_FAILED,
        passed=False,
        failed_tests=result["failed_tests"],
        error=result["error"],
        duration_ms=duration_ms,
        timed_out=result["timed_out"],
    )


def run_generated_function_isolated(
    generated: GeneratedCustomFunction,
    *,
    event_log: list[dict[str, Any]],
    run_tests: bool,
    timeout_seconds: float = 10.0,
    max_output_chars: int = 20_000,
) -> dict[str, Any]:
    """Execute generated code in a child process that can be killed on timeout."""

    parent_connection, child_connection = multiprocessing.Pipe(duplex=False)
    process = multiprocessing.Process(
        target=_child_execute_generated_function,
        args=(
            generated.model_dump(mode="json"),
            copy.deepcopy(event_log),
            run_tests,
            max_output_chars,
            child_connection,
        ),
    )
    started = time.perf_counter()
    process.start()
    child_connection.close()
    has_result = parent_connection.poll(timeout_seconds)
    duration_ms = int((time.perf_counter() - started) * 1000)
    if not has_result:
        process.terminate()
        process.join(1)
        parent_connection.close()
        return _isolated_failure("Generated function sandbox timed out.", duration_ms, timed_out=True)
    try:
        result = parent_connection.recv()
    except (EOFError, OSError):
        process.join(1)
        return _isolated_failure("Generated function sandbox process produced no result.", duration_ms)
    finally:
        parent_connection.close()
    process.join(1)
    result["duration_ms"] = duration_ms
    return result


def load_generated_function(generated: GeneratedCustomFunction):
    return IsolatedGeneratedFunction(generated)


class IsolatedGeneratedFunction:
    """Callable metadata wrapper; execution happens in a child process."""

    def __init__(self, generated: GeneratedCustomFunction) -> None:
        self.generated = generated

    def __call__(self, event_log: list[dict[str, Any]]):
        result = run_generated_function_isolated(
            self.generated,
            event_log=event_log,
            run_tests=False,
        )
        if not result["passed"]:
            raise ValueError(result["error"])
        return result["output"]


def _child_execute_generated_function(
    generated_payload: dict[str, Any],
    event_log: list[dict[str, Any]],
    run_tests: bool,
    max_output_chars: int,
    connection: Connection,
) -> None:
    try:
        generated = GeneratedCustomFunction.model_validate(generated_payload)
        namespace = _namespace(generated.allowed_imports)
        exec(generated.generated_code, namespace)
        function = _wrap_generated_function(
            namespace[generated.entry_function_name],
            generated.input_schema,
        )
        event_log_copy = copy.deepcopy(event_log)
        event_log_before = copy.deepcopy(event_log_copy)

        test_results: list[dict[str, Any]] = []
        if run_tests:
            for test in generated.generated_tests:
                test_namespace = dict(namespace)
                test_namespace["sample_event_log"] = copy.deepcopy(event_log_before)
                exec(test.test_code, test_namespace)
                for name, value in test_namespace.items():
                    if name.startswith("test_") and callable(value):
                        value()
                        test_results.append({"name": name, "status": "passed"})

        output = function(event_log_copy)
        if event_log_copy != event_log_before:
            raise ValueError("Generated function mutated the input event log.")
        output_text = json.dumps(output, default=_json_error)
        if len(output_text) > max_output_chars:
            raise ValueError("Generated function output exceeds size limit.")
        connection.send(
            {
                "passed": True,
                "test_results": test_results,
                "failed_tests": [],
                "output": output,
                "output_summary": repr(output)[:500],
                "output_size_chars": len(output_text),
                "error": None,
                "timed_out": False,
            }
        )
    except Exception as exc:
        connection.send(_isolated_failure(str(exc), duration_ms=None))
    finally:
        connection.close()


def _wrap_generated_function(function, input_schema: dict[str, Any]):
    def wrapper(event_log: list[dict[str, Any]]):
        args = [event_log]
        for parameter in list(inspect.signature(function).parameters.values())[1:]:
            if parameter.default is not inspect.Parameter.empty:
                continue
            args.append(_safe_default_for(parameter, input_schema))
        return function(*args)

    return wrapper


def _safe_default_for(parameter: inspect.Parameter, input_schema: dict[str, Any]):
    annotation = parameter.annotation
    if annotation in {int, "int"}:
        return 0
    if annotation in {float, "float"}:
        return 0.0
    if annotation in {bool, "bool"}:
        return False
    if parameter.name == "params":
        return _default_params(input_schema)
    if parameter.name in {"case_id_field", "case_id_column"}:
        return "case_id"
    if parameter.name in {"activity_field", "activity_column"}:
        return "activity"
    if parameter.name in {"timestamp_field", "timestamp_column"}:
        return "timestamp"
    if "transition" in parameter.name or "milestone" in parameter.name:
        return "shipment"
    if "window" in parameter.name:
        return "before_milestone"
    return ""


def _default_params(input_schema: dict[str, Any]) -> dict[str, Any]:
    properties = input_schema.get("properties", {}) if isinstance(input_schema, dict) else {}
    return {name: _default_value_for_name(name, schema) for name, schema in properties.items()}


def _default_value_for_name(name: str, schema: dict[str, Any]) -> Any:
    if name in {"case_id_field", "case_id_column"}:
        return "case_id"
    if name in {"activity_field", "activity_column"}:
        return "activity"
    if name in {"timestamp_field", "timestamp_column"}:
        return "timestamp"
    if "transition" in name or "milestone" in name:
        return "shipment"
    if "window" in name:
        return "before_milestone"
    if schema.get("type") == "boolean":
        return True
    if schema.get("type") == "integer":
        return 0
    if schema.get("type") == "number":
        return 0.0
    return ""


def _namespace(allowed_imports: list[str]) -> dict[str, Any]:
    return {
        "__builtins__": {
            **SAFE_BUILTINS,
            "__import__": _safe_import(set(allowed_imports) | SAFE_PLATFORM_IMPORTS),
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


def _json_error(value: Any):
    raise TypeError(f"Generated function output is not JSON-serializable: {type(value).__name__}")


def _isolated_failure(error: str, duration_ms: int | None, *, timed_out: bool = False) -> dict[str, Any]:
    return {
        "passed": False,
        "test_results": [],
        "failed_tests": ["sandbox"],
        "output": None,
        "output_summary": None,
        "output_size_chars": None,
        "error": error,
        "timed_out": timed_out,
        "duration_ms": duration_ms,
    }
