import ast
import re

from tool_registry.custom_function_schemas import (
    CustomFunctionLifecycleStatus,
    CustomFunctionValidationReport,
    GeneratedCustomFunction,
)


DISALLOWED_IMPORTS = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "requests",
    "httpx",
    "openai",
    "pathlib",
    "shutil",
    "pickle",
    "marshal",
    "importlib",
}
DISALLOWED_CALLS = {
    "dir",
    "eval",
    "exec",
    "compile",
    "getattr",
    "globals",
    "locals",
    "__import__",
    "open",
    "vars",
}
DISALLOWED_CALL_ROOTS = DISALLOWED_IMPORTS | {"Path", "subprocess", "socket", "requests", "httpx"}
MUTATING_METHODS = {
    "append",
    "extend",
    "insert",
    "pop",
    "remove",
    "clear",
    "update",
    "setdefault",
    "sort",
    "reverse",
}
MAX_CODE_CHARS = 12_000
MAX_AST_NODES = 1_500


def validate_generated_custom_function(
    generated: GeneratedCustomFunction,
) -> CustomFunctionValidationReport:
    """Validate generated read-only analysis code with AST checks."""

    issues: list[str] = []
    if len(generated.generated_code) > MAX_CODE_CHARS:
        issues.append("Generated code exceeds max length.")
    if not generated.generated_tests:
        issues.append("Generated tests are required.")
    if generated.business_action_capable:
        issues.append("Generated function is business-action capable.")
    if generated.modifies_event_log:
        issues.append("Generated function declares event-log mutation.")
    if generated.network_access_required or generated.file_write_required:
        issues.append("Generated function declares network or file-write access.")

    try:
        tree = ast.parse(generated.generated_code)
    except SyntaxError as exc:
        return _report([*issues, f"Syntax error: {exc}"])

    if sum(1 for _ in ast.walk(tree)) > MAX_AST_NODES:
        issues.append("Generated code exceeds max AST node count.")

    function_names = [
        node.name for node in tree.body if isinstance(node, ast.FunctionDef)
    ]
    if generated.entry_function_name not in function_names:
        issues.append("Entry function is missing.")
    if _normalized_name(generated.entry_function_name) != _normalized_name(generated.proposed_tool_name):
        issues.append("Entry function name must match proposed tool name.")

    for node in tree.body:
        if _is_allowed_top_level_node(node):
            continue
        issues.append("Top-level executable side effect is not allowed.")
        break

    allowed_imports = set(generated.allowed_imports)
    readonly_param_names = _entry_event_log_param_names(tree, generated.entry_function_name)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for name in _import_names(node):
                root_name = name.split(".", 1)[0]
                if root_name in DISALLOWED_IMPORTS or root_name not in allowed_imports:
                    issues.append(f"Import is not allowed: {name}")
        if isinstance(node, ast.Call):
            call_name = _call_name(node.func)
            if call_name in DISALLOWED_CALLS:
                issues.append(f"Call is not allowed: {call_name}")
            if call_name == "getattr" and _call_has_dunder_string(node):
                issues.append("Dunder attribute access is not allowed.")
            if (
                call_name
                and call_name.split(".")[-1] in MUTATING_METHODS
                and call_name.split(".", 1)[0] in readonly_param_names
            ):
                issues.append(f"Mutating method is not allowed: {call_name}")
            if call_name and call_name.split(".", 1)[0] in DISALLOWED_CALL_ROOTS:
                issues.append(f"Dangerous call target is not allowed: {call_name}")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            issues.append("Dunder attribute access is not allowed.")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            issues.append("Dunder name access is not allowed.")
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.Delete)):
            for target in _mutation_targets(node):
                if _targets_readonly_input(target, readonly_param_names):
                    issues.append("Input event log mutation is not allowed.")

    return _report(issues)


def _report(issues: list[str]) -> CustomFunctionValidationReport:
    is_valid = not issues
    return CustomFunctionValidationReport(
        status=(
            CustomFunctionLifecycleStatus.STATIC_VALIDATION_PASSED
            if is_valid
            else CustomFunctionLifecycleStatus.STATIC_VALIDATION_FAILED
        ),
        is_valid=is_valid,
        issues=sorted(set(issues)),
    )


def _is_allowed_top_level_node(node: ast.stmt) -> bool:
    if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef)):
        return True
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return True
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        value = node.value
        return isinstance(value, (ast.Constant, ast.List, ast.Tuple, ast.Dict, ast.Set))
    return False


def _import_names(node: ast.Import | ast.ImportFrom) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    return [node.module or ""]


def _call_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return None


def _entry_event_log_param_names(tree: ast.Module, entry_function_name: str) -> set[str]:
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == entry_function_name and node.args.args:
            return {node.args.args[0].arg}
    return {"event_log"}


def _mutation_targets(node: ast.Assign | ast.AugAssign | ast.Delete) -> list[ast.expr]:
    if isinstance(node, ast.Assign):
        return list(node.targets)
    if isinstance(node, ast.AugAssign):
        return [node.target]
    return list(node.targets)


def _targets_readonly_input(node: ast.expr, readonly_param_names: set[str]) -> bool:
    if isinstance(node, ast.Name):
        return node.id in readonly_param_names
    if isinstance(node, ast.Subscript):
        return _targets_readonly_input(node.value, readonly_param_names)
    if isinstance(node, ast.Attribute):
        return _targets_readonly_input(node.value, readonly_param_names)
    if isinstance(node, (ast.Tuple, ast.List)):
        return any(_targets_readonly_input(item, readonly_param_names) for item in node.elts)
    return False


def _call_has_dunder_string(node: ast.Call) -> bool:
    return any(isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("__") for arg in node.args)


def _normalized_name(value: str) -> str:
    words = re.sub(r"(?<!^)(?=[A-Z])", "_", value).replace("-", "_")
    return re.sub(r"[^a-z0-9_]", "", words.lower())
