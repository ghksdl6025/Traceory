from pathlib import Path

from agents import Runner

from orchestration.followup_routes import FollowUpRouteResult
from orchestration.runtime_event_log import RuntimeEventLogger
from pi_agents.multi_agent_agents import agent_for_model, custom_function_implementation_agent
from tool_registry.custom_analysis_registry import CustomAnalysisRegistry
from tool_registry.custom_function_sandbox import (
    load_generated_function,
    run_generated_function_sandbox,
)
from tool_registry.custom_function_schemas import (
    CustomAnalysisExecutionResult,
    CustomFunctionGenerationRequest,
    GeneratedCustomFunction,
    RegisteredCustomAnalysisTool,
    StoredCustomFunctionArtifact,
)
from tool_registry.custom_function_store import CustomFunctionArtifactStore
from tool_registry.custom_function_validator import validate_generated_custom_function
from tool_registry.proposal_store import ToolProposalStore
from tools.event_log_tools import load_log


async def execute_custom_analysis_followup(
    *,
    logger: RuntimeEventLogger,
    parent_event_id: str,
    followup_result: FollowUpRouteResult,
    proposal_store_path: Path,
    artifact_root: Path,
    decision: str,
    auto_register: bool,
    execute_once: bool,
    event_log_path: str | Path | None,
    model: str | None,
) -> tuple[StoredCustomFunctionArtifact | None, CustomAnalysisExecutionResult | None]:
    proposal_id = followup_result.metadata.get("proposal_id")
    if not proposal_id:
        logger.failed("Custom function generation failed", "Missing proposal_id", parent_event_id=parent_event_id)
        return None, None

    logger.completed("Custom function generation approval requested", parent_event_id=parent_event_id, proposal_id=proposal_id)
    if decision != "approve":
        activity = "Custom function generation rejected" if decision == "reject" else "Custom function registration skipped"
        logger.skipped(activity, parent_event_id=parent_event_id, proposal_id=proposal_id)
        return None, None

    logger.completed("Custom function generation approved", parent_event_id=parent_event_id, proposal_id=proposal_id)
    stored = ToolProposalStore(proposal_store_path).get_proposal(proposal_id)
    request = CustomFunctionGenerationRequest(
        proposal_id=proposal_id,
        proposed_tool_name=stored.proposal.name,
        purpose=stored.proposal.description,
        user_visible_generation_plan=(
            "Generate one read-only Python event-log analysis function, validate it, "
            "sandbox-test it, and optionally register it in the custom read-only registry."
        ),
        input_schema=stored.proposal.input_schema,
        output_schema=stored.proposal.output_schema,
    )

    implementation_started = logger.started(
        "Custom function implementation started",
        parent_event_id=parent_event_id,
        agent_name="custom_function_implementation_agent",
        proposal_id=proposal_id,
    )
    try:
        generated = (
            await generate_custom_function_implementation(request, model=model)
            if model
            else await generate_custom_function_implementation(request)
        )
        logger.completed(
            "Custom function implementation generated",
            parent_event_id=implementation_started.event_id,
            agent_name="custom_function_implementation_agent",
            proposal_id=proposal_id,
            tool_name=generated.entry_function_name,
        )

        validation_started = logger.started("Custom function static validation started", parent_event_id=parent_event_id, proposal_id=proposal_id)
        validation_report = validate_generated_custom_function(generated)
        logger.completed(
            "Custom function static validation completed",
            parent_event_id=validation_started.event_id,
            proposal_id=proposal_id,
            output_summary=f"valid={validation_report.is_valid}",
        )
        artifact_store = CustomFunctionArtifactStore(artifact_root)
        if not validation_report.is_valid:
            artifact = artifact_store.store(
                proposal_id=proposal_id,
                metadata=request.model_dump(mode="json"),
                generated=generated,
                validation_report=validation_report,
            )
            logger.failed("Custom function generation failed", "; ".join(validation_report.issues), parent_event_id=parent_event_id, proposal_id=proposal_id)
            logger.completed("Custom function artifact stored", parent_event_id=parent_event_id, proposal_id=proposal_id)
            return artifact, None

        sandbox_started = logger.started("Custom function sandbox test started", parent_event_id=parent_event_id, proposal_id=proposal_id)
        sandbox_result = run_generated_function_sandbox(generated)
        logger.completed(
            "Custom function sandbox test completed",
            parent_event_id=sandbox_started.event_id,
            proposal_id=proposal_id,
            output_summary=f"passed={sandbox_result.passed}",
            metadata={
                "timeout": sandbox_result.timed_out,
                "duration_ms": sandbox_result.duration_ms,
                "output_size_chars": sandbox_result.output_size_chars,
            },
        )
        if not sandbox_result.passed:
            artifact = artifact_store.store(
                proposal_id=proposal_id,
                metadata=request.model_dump(mode="json"),
                generated=generated,
                validation_report=validation_report,
                sandbox_result=sandbox_result,
            )
            logger.failed("Custom function generation failed", sandbox_result.error or "sandbox failed", parent_event_id=parent_event_id, proposal_id=proposal_id)
            logger.completed("Custom function artifact stored", parent_event_id=parent_event_id, proposal_id=proposal_id)
            return artifact, None

        registration = None
        execution_result = None
        if auto_register:
            handler = load_generated_function(generated)
            registration = RegisteredCustomAnalysisTool(
                proposal_id=proposal_id,
                name=generated.proposed_tool_name,
                description=generated.purpose,
                entry_function_name=generated.entry_function_name,
                input_schema=generated.input_schema,
                output_schema=generated.output_schema,
            )
            registry = CustomAnalysisRegistry()
            try:
                registry.register(
                    registration,
                    handler,
                    validation_report=validation_report,
                    sandbox_result=sandbox_result,
                )
            except Exception as exc:
                artifact = artifact_store.store(
                    proposal_id=proposal_id,
                    metadata=request.model_dump(mode="json"),
                    generated=generated,
                    validation_report=validation_report,
                    sandbox_result=sandbox_result,
                )
                logger.failed("Custom read-only function registration failed", str(exc), parent_event_id=parent_event_id, proposal_id=proposal_id)
                logger.completed("Custom function artifact stored", parent_event_id=parent_event_id, proposal_id=proposal_id)
                return artifact, None
            logger.completed("Custom read-only function registered", parent_event_id=parent_event_id, proposal_id=proposal_id, tool_name=registration.name)
            if execute_once:
                execution_started = logger.started(
                    "Custom read-only function execution started",
                    parent_event_id=parent_event_id,
                    proposal_id=proposal_id,
                    tool_name=registration.name,
                    evidence_type="event_log",
                )
                execution_result = registry.call_tool(registration.name, _current_event_log_records(event_log_path))
                execution_result = execution_result.model_copy(update={
                    "validation_status": validation_report.status,
                    "sandbox_status": sandbox_result.status,
                    "registration_status": registration.registration_status,
                    "registered_readonly": registration.registered_readonly,
                })
                event_kwargs = {
                    "parent_event_id": execution_started.event_id,
                    "proposal_id": proposal_id,
                    "tool_name": registration.name,
                    "metadata": {
                        "timeout": execution_result.timed_out,
                        "duration_ms": execution_result.duration_ms,
                        "output_size_chars": execution_result.output_size_chars,
                    },
                }
                if execution_result.executed_once:
                    logger.completed(
                        "Custom read-only function execution completed",
                        evidence_type="event_log",
                        output_summary="executed_as_event_log_evidence",
                        **event_kwargs,
                    )
                else:
                    logger.failed(
                        "Custom read-only function execution completed",
                        execution_result.error or "execution failed",
                        **event_kwargs,
                    )
        else:
            logger.skipped("Custom function registration skipped", parent_event_id=parent_event_id, proposal_id=proposal_id)

        artifact = artifact_store.store(
            proposal_id=proposal_id,
            metadata=request.model_dump(mode="json"),
            generated=generated,
            validation_report=validation_report,
            sandbox_result=sandbox_result,
            registration=registration,
            execution_result=execution_result,
        )
        logger.completed("Custom function artifact stored", parent_event_id=parent_event_id, proposal_id=proposal_id)
        return artifact, execution_result
    except Exception as exc:
        logger.failed("Custom function generation failed", str(exc), parent_event_id=parent_event_id, proposal_id=proposal_id)
        return None, None


async def generate_custom_function_implementation(
    request: CustomFunctionGenerationRequest,
    model: str | None = None,
) -> GeneratedCustomFunction:
    prompt = (
        "Generate a safe read-only custom process-analysis function for this "
        "approved proposal. Return GeneratedCustomFunction only.\n\n"
        f"{request.model_dump_json(indent=2)}"
    )
    result = await Runner.run(agent_for_model(custom_function_implementation_agent, model), prompt)
    output = result.final_output
    if isinstance(output, GeneratedCustomFunction):
        return output
    return GeneratedCustomFunction.model_validate(output)


def _current_event_log_records(event_log_path: str | Path | None) -> list[dict]:
    df = load_log(event_log_path).copy()
    df["timestamp"] = df["timestamp"].astype(str)
    return df.to_dict(orient="records")
