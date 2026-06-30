import asyncio

from pi_schemas.common import ProcessDiagnosisAnswer

from orchestration.evidence_collector import print_collected_evidence_debug
from legacy.single_agent.process_graph import process_graph

# =========================
# CLI conversation loop
# =========================
def print_policy_debug(policy) -> None:
    print('\n[Evidence Policy]')
    print(f"Needs event log: {policy.needs_event_log}")
    print(f"Needs waiting time: {policy.needs_waiting_time}")
    print(f"Needs case level analysis: {policy.needs_case_level_analysis}")
    print(f"Needs documentation: {policy.needs_documentation}")
    print(f"Needs clarification check: {policy.needs_clarification_check}")
    print(f"Reason: {policy.reason}")
    print()

def print_tool_plan_debug(plan):
    print("\n[Tool Plan]")

    print("- recommended_tools:")
    if not plan.recommended_tools:
        print("  - {tool}")
    else:
        for tool in plan.recommended_tools:
            print(f"  - {tool}")

    print("- required_evidence:")
    if not plan.required_evidence:
        print("  - None")
    else:
        for evidence in plan.required_evidence:
            print(f"  - {evidence}")

    print("- planning_notes:")
    if not plan.planning_notes:
        print("  - None")
    else:
        for note in plan.planning_notes:
            print(f"  - {note}")
    print()

def print_answer(answer: ProcessDiagnosisAnswer) -> None:
    print("\nAgent:\n")
    print(f"Status: {answer.status}")
    print(f"Summary: {answer.summary}")
    print(f"Main finding: {answer.main_finding}")
    print(f"Confidence: {answer.confidence}")

    if answer.clarification_question:
        print(f"\nClarification question: {answer.clarification_question}")

    print("\nEvidence:")
    if not answer.evidence:
        print("- No evidence provided.")
    else:
        for item in answer.evidence:
            print(
                f"- [{item.source_type} | {item.source_name}] "
                f"{item.metric}: {item.value}"
            )
            print(f"  Interpretation: {item.interpretation}")

    print(f"\nRecommended next check: {answer.recommended_next_check}")
    print()

async def main():
    conversation = []

    print("Process agent with LangGraph started. Type 'exit' or 'quit' to stop.\n")

    while True:
        user_input = input("You: ").strip()

        if user_input.lower() in {"exit", "quit"}:
            print("Goodbye.")
            break

        if not user_input:
            continue
        
        final_state = await process_graph.ainvoke({
            "user_input": user_input,
            "conversation": conversation
        })
            
        print_policy_debug(final_state["policy"])
        print_tool_plan_debug(final_state["tool_plan"])
        print_collected_evidence_debug(final_state["collected_evidence"])

        answer: ProcessDiagnosisAnswer = final_state["answer"]
        print_answer(answer)

        if final_state.get("log_saved"):
            print("\n[debug] Execution log saved to logs/executions.jsonl")

        conversation = final_state["updated_conversation"]

if __name__ == "__main__":
    asyncio.run(main())
