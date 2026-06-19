import re
from pathlib import Path
from typing import List, Any

from agents import function_tool
from tools.rag_retriever import retrieve_policy_chunks

def retrieve_process_policy_core(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """
    Vector-based RAG retrieval over process_policy.md
    This replaces the simple lexical retrieval.
    """
    return retrieve_policy_chunks(query=query, top_k=top_k)

def retrieve_process_documentation_core(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """
    Backward-compatible alias.
    """
    return retrieve_process_policy_core(query=query, top_k=top_k)

@function_tool
def retrieve_process_policy(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    return retrieve_process_policy_core(query=query, top_k=top_k)

@function_tool
def retrieve_process_documentation(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    return retrieve_process_documentation_core(query=query, top_k=top_k)
