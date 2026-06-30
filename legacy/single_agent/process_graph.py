from typing import Any, Optional, TypedDict

from agents import Runner
from langgraph.graph import END, START, StateGraph

from legacy.single_agent.agent import process_agent
from orchestration.evidence_collector import (
    CollectedEvidence, collect_evidence, format_collected_evidence_for_agent,
    has_tool_failure,
    needs_clarification_from_evidence
)

from orchestration.evidence_policy import EvidencePolicy, format_evidence_policy_for_agent, infer_required_evidence

from orchestration.tool_planner import ToolPlan, create_tool_plan, format_tool_plan_for_agent

from pi_schemas.common import ProcessDiagnosisAnswer

from legacy.single_agent.execution_logger import append_execution_log

class ProcessGraphState(TypedDict, total=False):
    user_input: str
    conversation: list[dict[str, Any]]

    policy: EvidencePolicy
    tool_plan: ToolPlan
    collected_evidence: CollectedEvidence

    policy_message: str
    tool_plan_message: str
    collected_evidence_message: str
    agent_input: str

    answer: ProcessDiagnosisAnswer
    updated_conversation: list[dict[str, Any]]
    log_saved: bool

def infer_policy_node(state: ProcessGraphState) -> dict:
    user_input = state['user_input']
    policy = infer_required_evidence(user_input)

    return {
        'policy': policy,
        'policy_message': format_evidence_policy_for_agent(policy)
    }

def create_tool_plan_node(state: ProcessGraphState) -> dict:
    user_input = state['user_input']
    policy = state['policy']

    tool_plan = create_tool_plan(
        user_question=user_input,
        policy=policy
    )

    return {
        'tool_plan': tool_plan,
        'tool_plan_message': format_tool_plan_for_agent(tool_plan)
    }

async def collect_evidence_node(state: ProcessGraphState) -> dict:
    collected_evidence = await collect_evidence(
    user_input = state['user_input'],
    policy = state['policy'],
    tool_plan = state['tool_plan']
    )

    return {
        'collected_evidence': collected_evidence,
        'collected_evidence_message': format_collected_evidence_for_agent(collected_evidence)
    }

def build_agent_input_node(state: ProcessGraphState) -> dict:
    user_input = state['user_input']
    policy = state['policy']
    tool_plan = state['tool_plan']
    collected_evidence = state['collected_evidence']

    agent_input = f"""
    User question: {user_input}

    Evidence policy: {policy}

    Recommended tool plan: {tool_plan}

    Collected evidence: {collected_evidence}

    Now produce a structured process diagnosis answer based only on the evidence above.
    """
    

    return {
        "agent_input": agent_input
    }

def log_execution_node(state):
    append_execution_log(state)
    return {
        "log_saved": True
    }

def route_after_evidence_collection(state: ProcessGraphState) -> str:
    """
    Route the workflow after deterministic evidence collection.
    """

    collected_evidence = state.get("collected_evidence", {})

    if has_tool_failure(collected_evidence):
        return "tool_failed"
    if needs_clarification_from_evidence(collected_evidence):
        return "needs_clarification"
    
    return "evidence_ok"

def generate_tool_error_answer_node(state: ProcessGraphState) -> dict:
    collected_evidence = state.get("collected_evidence", {})

    answer = {
        "status": "tool_failed",
        "summary": "The question could not be answered because evidence collection failed.",
        "main_finding": "No reliable process diagnosis can be made until the tool failure is fixed.",
        "evidence": [
            {
                "source_type": "agent_inference",
                "source_name": "system",
                "metric": "tool_failure",
                "value": str(collected_evidence),
                "interpretation": "A required MCP/process mining tool failed during evidence collection.",
            }
        ],
        "recommended_next_check": "Check the MCP server tool names, server status, and evidence collector configuration.",
        "clarification_question": None,
        "confidence": "low",
    }

    return {"answer": answer}

def ask_clarification_node(state: ProcessGraphState) -> dict:
    collected_evidence = state.get("collected_evidence", {})
    candidates = collected_evidence.get("transition_candidates", [])

    has_no_candidates = (
        isinstance(candidates, list) and len(candidates) == 1
        and isinstance(candidates[0], dict)
        and "no transitions found" in candidates[0].get("message", "").lower()
    )

    if has_no_candidates:
        clarification_question = (
            "I could not directly map 'approval step' to a transition in the event log."
            "Do you mean 'Create Order -> Approve Order' or 'Approve Order -> Ship Goods'?"
        )
        candidate_value = str(candidates)
    else:
        candidate_text = "\n".join([f"- {candidate}" for candidate in candidates])

        clarification_question = (
            "Which transition do you mean?\n"
            f"{candidate_text}"
        )

    answer = {
        "status": "needs_clarification",
        "summary": "The question is ambiguous because multiple relevant transitions were found.",
        "main_finding": "A specific transition is needed before evaluating the delay.",
        "evidence": [
            {
                "source_type": "event_log",
                "source_name": "MCP transition discovery",
                "metric": "transition_candidates",
                "value": candidate_value,
                "interpretation": "Multiple candidate transitions match the user's question.",
            }
        ],
        "recommended_next_check": "Select the transition to analyze.",
        "clarification_question": clarification_question,
        "confidence": "medium",
    }

    return {"answer": answer}

async def generate_answer_node(state: ProcessGraphState) -> dict:
    conversation = state.get('conversation', [])
    agent_input = state["agent_input"]

    if conversation:
        conversation.append({
            "role": "user",
            "content": agent_input
        })
        result = await Runner.run(process_agent, conversation
        )
    else:
        result = await Runner.run(process_agent, agent_input)

    answer: ProcessDiagnosisAnswer = result.final_output

    return {
        "answer": answer,
        "updated_conversation": result.to_input_list()
    }

def build_process_graph():
    graph = StateGraph(ProcessGraphState)

    graph.add_node("infer_policy", infer_policy_node)
    graph.add_node("create_tool_plan", create_tool_plan_node)
    graph.add_node("collected_evidence", collect_evidence_node)
    graph.add_node("build_agent_input", build_agent_input_node)
    graph.add_node("generate_answer", generate_answer_node)
    graph.add_node("log_execution", log_execution_node)
    graph.add_node("generate_tool_error_answer", generate_tool_error_answer_node)
    graph.add_node("ask_clarification", ask_clarification_node)

    graph.add_edge(START, "infer_policy")
    graph.add_edge("infer_policy", "create_tool_plan")
    graph.add_edge("create_tool_plan", "collected_evidence")
    graph.add_conditional_edges(
        "collected_evidence",
        route_after_evidence_collection, {
            "tool_failed": "generate_tool_error_answer",
            "needs_clarification": "ask_clarification",
            "evidence_ok": "build_agent_input"
        }
    )
    graph.add_edge("build_agent_input", "generate_answer")
    graph.add_edge("generate_tool_error_answer", END)
    graph.add_edge("ask_clarification", END)
    graph.add_edge("generate_answer", END)
    graph.add_edge("log_execution", END)

    return graph.compile()

process_graph = build_process_graph()
