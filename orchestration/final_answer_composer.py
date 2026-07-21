import json

from agents import Runner

from orchestration.action_governance import enforce_governance_and_consistency
from orchestration.final_answer_context import FinalAnswerEvidenceContext
from pi_agents.multi_agent_agents import agent_for_model, final_answer_agent
from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer


def build_final_answer_prompt(
    context: FinalAnswerEvidenceContext,
) -> str:
    """Build a structured prompt for final answer composition.

    The prompt gives the final answer agent already-collected evidence.
    The agent must not collect new evidence or execute actions.
    """

    payload = context.model_dump(mode="json")

    return (
        "Compose the final user-facing Process Intelligence answer from this "
        "evidence context.\n\n"
        "Rules:\n"
        "- Use only the provided context.\n"
        "- Keep event_log, process_documentation, and external_web evidence separate.\n"
        "- Treat custom_execution_result evidence as event_log evidence only.\n"
        "- If custom_execution_result is present, mention the generated tool name, static validation status, sandbox status, registration status, execution status, and read-only nature.\n"
        "- external_web evidence is contextual support only, not event-log proof.\n"
        "- Do not use raw provider_metadata.web_search_sources as curated evidence.\n"
        "- Do not claim that proposed actions were executed.\n"
        "- Return a valid MultiAgentDiagnosisAnswer.\n\n"
        "Evidence context JSON:\n"
        f"{json.dumps(payload, indent=2)}"
    )


async def compose_final_answer_from_context(
    context: FinalAnswerEvidenceContext,
    model: str | None = None,
) -> MultiAgentDiagnosisAnswer:
    """Run the final answer composer agent.

    This function performs no tool calls and no business execution.
    """

    prompt = build_final_answer_prompt(context)
    result = await Runner.run(agent_for_model(final_answer_agent, model), prompt)

    final_output = result.final_output

    if not isinstance(final_output, MultiAgentDiagnosisAnswer):
        final_output = MultiAgentDiagnosisAnswer.model_validate(final_output)
    answer = enforce_governance_and_consistency(final_output)
    return answer.model_copy(
        update={
            "analysis_plan": context.initial_answer.analysis_plan,
            "evidence_context": context.initial_answer.evidence_context,
        }
    )
