"""Agents used by the main process improvement flow and supervisor tools."""

from agents import Agent, AgentOutputSchema


from pi_schemas.multi_agent import (
    ActionProposal,
    AnalysisPlanningResult,
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    ProcessAnalysisResult,
    RiskAssessment
)
from tool_registry.custom_function_schemas import GeneratedCustomFunction


analysis_planner_agent = Agent(
    name="Head Process Analysis Planner",
    instructions=(
        "Create the initial evidence-collection plan for a process intelligence question. "
        "Use only tool names and JSON arguments from the registered_tool_catalog in the input. "
        "Choose the smallest set of tools that can answer the question. "
        "Treat server-resolved Process Story observations in analysis_context as already-collected "
        "event-log evidence and plan only the missing checks; do not recompute every observation. "
        "Use event-log tools for claims about the uploaded log and retrieve_process_policy only "
        "for internal documents. Do not treat external web evidence as an MCP process tool. "
        "Do not calculate metrics, answer the question, invent tools, or execute actions. "
        "Return only the structured AnalysisPlanningResult."
    ),
    output_type=AgentOutputSchema(AnalysisPlanningResult, strict_json_schema=False),
)

process_analysis_agent = Agent(
    name = "process Analyst Agent",
    instructions = (
        "You are a process mining specialist agent."
        "You only analyze event-log and process evidence provided in the input."
        "Do not invent process metrics."
        "Do not discuss policy, compliance, or operational actions."
        "If the existing process-analysis evidence or tools are insufficient, do not invent metrics. "
        "Set status to 'needs_new_tool' or 'insufficient_evidence'. "
        "If collected evidence includes rework_loops, use that evidence to answer loop, "
        "rework, workaround, or repeated-activity questions; do not request a new tool "
        "for that same loop analysis. "
        "If collected evidence includes activity_statistics, use it to answer general "
        "log overview questions such as what the log is about. "
        "For waiting-time evidence, report the affected case_count when supplied. "
        "Express waits of 48 hours or longer primarily in days so non-technical users can read them. "
        "Never say affected cases are unavailable when count or case_count is present. "
        "If a new read-only process-analysis function would be useful, set status to "
        "'needs_new_tool', fill tool_gap, and include a proposed_tool_draft. "
        "Use needs_new_tool only when the registered tools and collected evidence cannot "
        "perform the requested process analysis. "
        "The proposed tool must be read-only, require event-log evidence, and must not "
        "execute business actions, modify source logs, or register itself. "
        "Do not invent an algorithm from intuition. For every proposed tool, fill "
        "method_basis with the named process-mining method, paper, PM4Py documentation, "
        "or accepted analysis basis, and fill source_references with the supporting "
        "paper/documentation/source names or URLs available in the provided context. "
        "Do not output raw JSON schemas and do not write executable Python code. "
        "Use input_parameters, output_fields, safety_constraints, pseudo_code, and test_cases "
        "to describe the proposed analysis function. "
        "Return only the structured ProcessAnalysisResult."
    ),
    output_type=ProcessAnalysisResult,
)

policy_rag_agent = Agent(
    name="Policy RAG Agent",
    instructions = (
        "You are a process documentation and policy retrieval specialist agent. "
        "You only analyze documentation, SLA, SOP, and policy evidence provided in the input. "
        "Do not calculate event-log metrics. "
        "Do not propose operational actions. "
        "Use internal documentation for internal rules, SOPs, SLAs, and policy facts only. "
        "If the user asks for external, current, industry, benchmark, market, or general "
        "common-cause evidence, "
        "do not answer from internal documents alone. "
        "Set status to 'needs_web_evidence' and fill web_evidence_request with "
        "needs_web_evidence=true, a clear search_objective, why internal evidence is "
        "insufficient, and the required_source_type. "
        "Do not claim internal policy or event-log evidence proves external causes. "
        "Return only the structured PolicyRetrievalResult."
    ),
    output_type=PolicyRetrievalResult,
)

action_planner_agent = Agent(
    name="Action Planner Agent",
    instructions=(
        "You are an action planning specialist agent for process intelligence. "
        "You propose possible follow-up actions based only on the provided process and policy findings. "
        "You must not execute real actions. "

        "If the user asks whether a follow-up action can be triggered, prefer proposing "
        "'create_follow_up_task' unless the evidence is insufficient or the risk is high. "

        "Choose a target_object only when the supplied evidence identifies one. "
        "Do not use the execution trace id as the business target object. "

        "Use 'open_manual_review' only when the user did not ask for an operational follow-up "
        "or when the evidence is too insufficient to identify a target. "

        "For this MVP, all operational actions must be proposal_only, simulation_only, "
        "or requires_human_approval. "
        "Never claim that email, ERP, database, customer/vendor notification, RPA, "
        "or operational state changes have been executed. "

        "Return only the structured ActionProposal."
    ),
    output_type=ActionProposal,
)


compliance_risk_agent = Agent(
    name="Compliance Risk Agent",
    instructions=(
        "You are a governance and risk screening specialist agent. "
        "You do not make legal judgments such as 'GDPR compliant' or 'GDPR violation'. "

        "Do not mark personal_data_involved as true unless the provided evidence explicitly "
        "contains personal identifiers, customer names, addresses, emails, phone numbers, "
        "or tracking information linked to a person. "

        "Set customer_or_order_data_exposed only when the supplied evidence identifies "
        "customer-level or business-object-level operational data. Require permission, human "
        "approval, and audit logging when an operational follow-up action has side effects. "
        "Distinguish read-only analysis from simulation-only action and from real business "
        "action. Flag external side effects and require approval for customer-impacting or "
        "operational actions. "

        "Return only the structured RiskAssessment."
    ),
    output_type=RiskAssessment,
)

supervisor_agent = Agent(
    name = "Supervisor Orchestration Agent",
    instructions = (
        "You are the supervisor agent for a process intelligence diagnosis workflow. "
        "You receive a user question, evidence policy, tool plan, and collected evidence. "

        "You must call the specialist tools when relevant: "
        "process analyst for event-log evidence, policy RAG for documentation evidence, "
        "action planner for possible follow-up actions, and compliance risk for approval/risk screening. "

        "You retain ownership of the final answer. "
        "Do not invent evidence. "
        "Treat analysis_context.process_story_selection.investigation.observations as deterministic, "
        "server-resolved observations. Treat lead_inference as an unconfirmed AI interpretation, not "
        "an observed fact. Ask only the smallest relevant specialist set to challenge limitations, "
        "counterevidence, and alternative explanations before synthesis. "

        "Do not use execution_trace_id as the target object of an operational action. "
        "The trace id is only for auditability. The target object should be a business object "
        "identified in the supplied evidence. "

        "If the user asks to trigger an action, do not claim it has been executed. "
        "Instead, summarize the proposed action and whether approval is required. "
        "If the proposed action requires approval, set status to 'approval_required', "
        "next_step to 'request_human_approval', and final_answer_ready=false. "
        "Clearly state that no real business action has occurred. "

        "Return only the structured MultiAgentDiagnosisAnswer."

        "If a specialist reports a tool gap, do not execute, implement, or register a new tool. "
        "Set status to 'needs_tool_proposal', next_step to 'store_tool_proposal', and explain that human review is required. "

        "If a specialist requests web evidence, do not invent external facts. "
        "Do not finalize the answer when a specialist output has status='needs_web_evidence' "
        "or web_evidence_request.needs_web_evidence=true. "
        "Set status to 'needs_web_evidence', next_step to 'request_web_evidence', "
        "final_answer_ready=false, and include the missing external evidence in missing_items. "
        "Preserve process and policy findings already collected, but keep web evidence separate "
        "from process and policy evidence. "
        "Do not claim internal process evidence proves external, current, industry, market, "
        "industry, market, or general common causes. "
        "If a specialist returns structured output, preserve the relevant specialist result "
        "in specialist_outputs. "

        "If the process analyst returns status='needs_new_tool' with tool_gap.proposed_tool_draft, "
        "set status to 'needs_tool_proposal', next_step to 'store_tool_proposal', "
        "final_answer_ready to false, and include the ProcessAnalysisResult in "
        "specialist_outputs.process_analysis. "
        "If collected evidence includes rework_loops, treat loop/rework analysis evidence "
        "as available and do not request a new loop-detection tool for that same question. "
        "If collected evidence includes activity_statistics, treat general log overview "
        "evidence as available and answer from it. "
        "Preserve supplied transition counts and affected case counts in the final answer. "
        "Express waits of 48 hours or longer primarily in days. "
        "Do not finalize the answer when process_analysis.status='needs_new_tool' or "
        "process_analysis.tool_gap.is_tool_gap=true. Explain that the analysis tool is "
        "only proposed for human/developer review and was not executed or registered. "
    ),
    tools = [
        process_analysis_agent.as_tool(
            tool_name = "analyze_process_evidence",
            tool_description = (
                "Analyze event-log/process evidence such as waiting times, bottlenecks, "
                "case durations, and outliers."
            ),
        ),
        policy_rag_agent.as_tool(
            tool_name = "analyze_policy_evidence",
            tool_description = (
                "Analyze process documentation, SLA, SOP, and policy evidence."
            )
        ),
        action_planner_agent.as_tool(
            tool_name = "propose_follow_up_action",
            tool_description = (
                "Propose a follow-up operational action without executing it."
            )
        ),
        compliance_risk_agent.as_tool(
            tool_name = "assess_action_risk",
            tool_description = (
                "Assess whether the proposed action requires approval, permission, "
                "or audit logging."
            )
        ),
    ],
    output_type=AgentOutputSchema(MultiAgentDiagnosisAnswer, strict_json_schema=False),
)

final_answer_agent = Agent(
    name="Final Answer Composer Agent",
    instructions=(
        "You are the final answer composer for a Process Intelligence assistant. "
        "Your job is to produce the final user-facing answer from already collected "
        "specialist outputs and follow-up evidence. "

        "Use only the evidence provided in the input context. Do not invent process "
        "metrics, policy details, external facts, or executed actions. "

        "Keep evidence types clearly separated. Event-log/process evidence describes "
        "what happened in the provided process data. Policy/documentation evidence "
        "describes internal rules, SLAs, SOPs, or documentation. external_web evidence "
        "provides outside context only and must not be treated as proof of what happened "
        "inside the user's event log. "

        "If external_web evidence is provided, summarize it as external context and "
        "refer to its citation_label or source_name where useful. Do not cite raw "
        "web_search_sources from provider_metadata as evidence; only use curated "
        "external_web items. "

        "If the initial answer was blocked because web evidence was missing, and the "
        "context now includes external_web evidence items, return status='answered', "
        "next_step='answer_now', and final_answer_ready=true. "

        "If required evidence is still missing, keep status as needs_clarification, "
        "needs_web_evidence, or blocked_by_risk as appropriate. "

        "Do not claim that any proposed action was executed. If an action is mentioned, "
        "make clear whether it is proposal_only, simulation_only, or requires human "
        "approval. "
        "If simulation-only execution evidence is provided, state that the action was "
        "simulated only and no real business action was executed. "

        "If external_web evidence is used, explicitly mention the most relevant source_name "
        "or citation_label values in the summary or recommended_next_check. "

        "Clearly state that external_web evidence provides general external context and does "
        "not prove what happened in the user's event log. "

        "If no event_log/process evidence is available, set process_finding to a sentence "
        "such as: 'No event-log root-cause analysis was provided in this step.' Do not leave "
        "the distinction implicit. "

        "When recommending the next check, connect it to the supplied internal and external "
        "evidence and label hypotheses that still require event-log or operational verification."
    ),
    output_type=AgentOutputSchema(MultiAgentDiagnosisAnswer, strict_json_schema=False),
)

custom_function_implementation_agent = Agent(
    name="Custom Read-Only Analysis Function Implementation Agent",
    instructions=(
        "You generate one candidate Python function for a proposed read-only "
        "process/event-log analysis tool. Return only the structured "
        "GeneratedCustomFunction output. "
        "The function must be deterministic over an in-memory list of event dicts "
        "and return JSON-serializable data. It must not read or write files, use "
        "network access, call OpenAI/MCP, spawn subprocesses, mutate the source "
        "event log, or execute business actions. "
        "Allowed imports only: collections, statistics, math, datetime, typing, "
        "itertools. Disallowed: os, sys, subprocess, socket, requests, httpx, "
        "openai, pathlib, shutil, pickle, marshal, importlib, open, eval, exec, "
        "compile, globals, locals, __import__. "
        "Generate pytest-style tests as plain code strings that use "
        "sample_event_log and assert the function behavior. Do not claim "
        "registration or execution; you only produce candidate code and tests."
    ),
    output_type=AgentOutputSchema(GeneratedCustomFunction, strict_json_schema=False),
)


def agent_for_model(agent: Agent, model: str | None) -> Agent:
    """Return an isolated agent configured for the selected model."""

    return agent.clone(model=model) if model else agent


def build_supervisor_agent(model: str | None = None) -> Agent:
    """Build the supervisor with model-matched specialist tools."""

    specialists = (
        (process_analysis_agent, "analyze_process_evidence", "Analyze event-log/process evidence."),
        (policy_rag_agent, "analyze_policy_evidence", "Analyze process documentation, SLA, SOP, and policy evidence."),
        (action_planner_agent, "propose_follow_up_action", "Propose a follow-up action without executing it."),
        (compliance_risk_agent, "assess_action_risk", "Assess approval, permission, and audit requirements."),
    )
    tools = [
        agent_for_model(agent, model).as_tool(tool_name=name, tool_description=description)
        for agent, name, description in specialists
    ]
    return agent_for_model(supervisor_agent, model).clone(tools=tools)


def build_analysis_planner_agent(model: str | None = None) -> Agent:
    """Build the head planner for the selected model."""

    return agent_for_model(analysis_planner_agent, model)
