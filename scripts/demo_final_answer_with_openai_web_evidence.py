from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import asyncio
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.final_answer_composer import compose_final_answer_from_context
from orchestration.final_answer_context import build_final_answer_evidence_context
from orchestration.followup_routes import handle_multi_agent_follow_up_route
from pi_schemas.multi_agent import (
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    SpecialistOutputs,
    SupervisorNextStep,
    WebEvidenceRequest,
)
from web_evidence.openai_provider import OpenAIWebEvidenceProvider


def build_initial_answer_requiring_web_evidence() -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status="needs_web_evidence",
        summary=(
            "Internal shipment SLA evidence is available, but external context is "
            "needed to explain common shipment delay root causes."
        ),
        policy_finding=(
            "Internal policy defines shipment SLA thresholds, but it does not "
            "describe external logistics or warehouse-fulfillment root causes."
        ),
        confidence="low",
        execution_trace_id="trace-live-final-answer-demo",
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        missing_items=["external shipment delay root-cause evidence"],
        specialist_outputs=SpecialistOutputs(
            policy_retrieval=PolicyRetrievalResult(
                status="needs_web_evidence",
                relevant_policy=(
                    "Shipment should happen within 24-48 hours after approval."
                ),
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


async def run_demo(
    *,
    model: str,
    max_results: int,
    force_search: bool,
) -> dict:
    provider = OpenAIWebEvidenceProvider(
        model=model,
        max_results=max_results,
        force_search=force_search,
    )

    initial_answer = build_initial_answer_requiring_web_evidence()

    followup_result = handle_multi_agent_follow_up_route(
        answer=initial_answer,
        proposal_store_path=Path("logs/tool_proposals.json"),
        web_evidence_provider=provider,
    )

    context = build_final_answer_evidence_context(
        initial_answer=initial_answer,
        followup_result=followup_result,
    )

    final_answer = await compose_final_answer_from_context(context)

    return {
        "initial_answer": initial_answer.model_dump(mode="json"),
        "followup_result": followup_result.model_dump(mode="json"),
        "final_answer_context": context.model_dump(mode="json"),
        "final_answer": final_answer.model_dump(mode="json"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Live demo: supervisor needs web evidence -> OpenAI web_search "
            "retrieves external evidence -> final answer composer responds."
        )
    )
    parser.add_argument("--model", default="gpt-5.5")
    parser.add_argument("--max-results", type=int, default=5)
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--debug", action="store_true")

    args = parser.parse_args()

    result = asyncio.run(
        run_demo(
            model=args.model,
            max_results=args.max_results,
            force_search=not args.auto,
        )
    )

    if args.debug:
        followup = result["followup_result"]
        web_result = followup.get("metadata", {}).get("web_evidence_result", {})
        provider_metadata = web_result.get("provider_metadata", {})
        final_answer = result["final_answer"]

        print("=== Final Answer With OpenAI Web Evidence Demo ===")
        print(f"Follow-up route: {followup.get('route')}")
        print(f"Follow-up status: {followup.get('status')}")
        print(f"Provider: {web_result.get('provider_name')}")
        print(f"Evidence items: {len(web_result.get('items', []))}")
        print(f"Web search calls: {provider_metadata.get('web_search_call_count')}")
        print(f"Web search sources: {len(provider_metadata.get('web_search_sources', []))}")
        print(f"Final answer status: {final_answer.get('status')}")
        print(f"Final answer ready: {final_answer.get('final_answer_ready')}")
        print(f"Final next step: {final_answer.get('next_step')}")
        print()

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()