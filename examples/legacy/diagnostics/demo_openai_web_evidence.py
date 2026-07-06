import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from web_evidence.openai_provider import OpenAIWebEvidenceProvider
from web_evidence.schemas import ExternalWebSearchRequest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Demo real OpenAI web_search-backed external evidence retrieval."
    )
    parser.add_argument(
        "--query",
        default="shipment delay root causes in order fulfillment operations",
    )
    parser.add_argument(
        "--objective",
        default="Find external evidence about common shipment delay root causes.",
    )
    parser.add_argument(
        "--reason",
        default="Internal policy only defines SLA thresholds and does not describe external root causes.",
    )
    parser.add_argument(
        "--source-type",
        default="reputable logistics, operations, or supply-chain source",
    )
    parser.add_argument("--max-results", type=int, default=5)
    parser.add_argument("--model", default="gpt-5.5")
    parser.add_argument("--auto", action="store_true")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print provider metadata, including web_search_call source metadata when available."
    )

    args = parser.parse_args()

    provider = OpenAIWebEvidenceProvider(
        model=args.model,
        max_results=args.max_results,
        force_search=not args.auto,
    )

    request = ExternalWebSearchRequest(
        query=args.query,
        objective=args.objective,
        reason_internal_evidence_is_insufficient=args.reason,
        required_source_type=args.source_type,
        max_results=args.max_results,
    )

    result = provider.search(request)
    payload = result.model_dump(mode="json")
    if args.debug:
        print("=== Live OpenAI Web Evidence Demo ===")
        print(f"Provider: {result.provider_name}")
        print(f"Status: {result.status}")
        print(f"Model: {args.model}")
        print(f"Force search: {not args.auto}")
        print(f"Evidence items: {len(result.items)}")
        print(
            "Web search calls:",
            result.provider_metadata.get("web_search_call_count"),
        )
        print(
            "Web search sources:",
            len(result.provider_metadata.get("web_search_sources", [])),
        )
        print()

    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
