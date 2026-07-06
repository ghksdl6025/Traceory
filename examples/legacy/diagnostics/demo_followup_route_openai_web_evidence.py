import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.followup_routes import handle_multi_agent_follow_up_route
from pi_schemas.multi_agent import (
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    SpecialistOutputs,
    SupervisorNextStep,
    WebEvidenceRequest,
)
from web_evidence.openai_provider import OpenAIWebEvidenceProvider


def build_answer_requiring_web_evidence() -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status="needs_web_evidence",
        summary=(
            "Internal shipment SLA policy exists, but external evidence is needed "
            "to understand common shipment delay root causes."
        ),
        policy_finding=(
            "Internal policy defines shipment SLA thresholds, but does not explain "
            "external logistics or warehouse-fulfillment root causes."
        ),
        confidence="low",
        execution_trace_id="trace-live-web-demo",
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        missing_items=["external shipment delay root-cause evidence"],
        specialist_outputs=SpecialistOutputs(
            policy_retrieval=PolicyRetrievalResult(
                status="needs_web_evidence",
                relevant_policy="Shipment should happen within 24-48 hours after approval.",
                sla_threshold="24-48 hours",
                web_evidence_request=WebEvidenceRequest(
                    needs_web_evidence=True,
                    search_objective=(
                        "Find common causes of shipment delays in warehouse "
                        "fulfillment and logistics operations."
                    ),
                    why_internal_evidence_is_insufficient=(
                        "Internal policy only defines SLA thresholds and does not "
                        "describe external or operational root causes."
                    ),
                    required_source_type=(
                        "reputable logistics, shipping, fulfillment, or supply-chain source"
                    ),
                ),
                confidence="low",
            )
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Demo follow-up route using real OpenAI web_search evidence provider."
    )
    parser.add_argument("--model", default="gpt-5.5")
    parser.add_argument("--max-results", type=int, default=5)
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    provider = OpenAIWebEvidenceProvider(
        model=args.model,
        max_results=args.max_results,
        force_search=not args.auto,
    )

    answer = build_answer_requiring_web_evidence()

    result = handle_multi_agent_follow_up_route(
        answer=answer,
        proposal_store_path=Path("logs/tool_proposals.json"),
        web_evidence_provider=provider,
    )

    payload = result.model_dump(mode="json")

    if args.debug:
        web_result = payload.get("metadata", {}).get("web_evidence_result", {})
        provider_metadata = web_result.get("provider_metadata", {})

        print("=== Follow-up Route OpenAI Web Evidence Demo ===")
        print(f"Route handled: {payload.get('handled')}")
        print(f"Route: {payload.get('route')}")
        print(f"Status: {payload.get('status')}")
        print(f"Provider: {web_result.get('provider_name')}")
        print(f"Evidence items: {len(web_result.get('items', []))}")
        print(f"Web search calls: {provider_metadata.get('web_search_call_count')}")
        print(f"Web search sources: {len(provider_metadata.get('web_search_sources', []))}")
        print()

    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
