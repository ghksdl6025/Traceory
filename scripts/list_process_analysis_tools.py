from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


import argparse
import json
from typing import Any

from tool_registry.process_analysis_registry import build_process_analysis_tool_registry

def list_process_analysis_tools(include_disabled: bool = False) -> list[dict[str, Any]]:
    """Return registered process analysis metadata as JSON dicts."""
    registry = build_process_analysis_tool_registry()

    return [
        spec.model_dump(mode='json')
        for spec in registry.list_tools(include_disabled=include_disabled)
    ]

def print_human_readable_tools(tools: list[dict[str, Any]]) -> None:
    """Print process analysis tool metadata in a compact human-readable form."""
    for tool in tools:
        print(f"- {tool['name']}")
        print(f"  Description: {tool['description']}")
        print(f"  Required evidence: {', '.join(tool['required_evidence'])}")
        print(f"  Approval requirement: {tool['approval_requirement']}")
        print(f"  Safety level: {tool['safety_level']}")
        
        constraints = tool.get("safety_constraints", [])
        if constraints:
            print("  Safety constraints:")
            for constraint in constraints:
                print(f"    - {constraint}")
        
        print()

def main() -> None:
    parser = argparse.ArgumentParser(
        description="List registered controlled process analysis tools."
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print tool metadata as JSON."
    )
    parser.add_argument(
        "--include-disabled",
        action="store_true",
        help="Include disabled tools in the output."
    )

    args = parser.parse_args()
    
    tools = list_process_analysis_tools(include_disabled=args.include_disabled)
    
    if args.json:
        print(json.dumps(tools, indent=2))
    else:
        print_human_readable_tools(tools)

if __name__=="__main__":
    main()