
"""
Automotive knowledge search tool.

Wraps the existing release-controlled LCEL RAG chain.

The tool exposes only public RAG responses.
"""

import logging

from threading import Lock

from langchain_core.tools import tool

from tools.tool_schemas import (
    KnowledgeSearchInput
)


logger = logging.getLogger(__name__)


TOOL_VERSION = "1.0.0"


# ==========================================
# 1. SHARED RAG INSTANCE
# ==========================================

_rag_chain = None

_initialization_lock = Lock()


# ==========================================
# 2. LAZY INITIALIZATION
# ==========================================

def get_rag_chain():

    global _rag_chain

    if _rag_chain is None:

        with _initialization_lock:

            if _rag_chain is None:

                logger.info(
                    "Initializing RAG for knowledge tool."
                )

                from rag_chain import create_rag_chain

                _rag_chain = create_rag_chain(
                    top_k=5,
                    candidate_k=30
                )

    logger.info("RAG chain ready; cached instance reused on subsequent calls")
    return _rag_chain


# ==========================================
# 3. SAFE TOOL FAILURE
# ==========================================

def build_tool_failure() -> dict:

    return {
        "status": "blocked",

        "answer_status": None,

        "message": (
            "Automotive knowledge search "
            "could not complete the request."
        ),

        "response": None,

        "citations": [],

        "validation_status": "not_performed",

        "semantic_verification": "not_performed",

        "regulatory_compliance_verified": False
    }


# ==========================================
# 4. LANGCHAIN TOOL
# ==========================================

@tool(
    "automotive_knowledge_search",
    args_schema=KnowledgeSearchInput
)
def automotive_knowledge_search(
    question: str
) -> dict:
    """
    Search published automotive engineering standards
    in the ARAI Automotive Industry Standards knowledge
    base.

    Use this tool for automotive regulatory requirements,
    AIS standards, technical specifications, braking,
    ADAS, safety requirements, vehicle categories,
    engineering clauses and approval requirements.

    This tool is read-only.

    It returns release-controlled engineering findings,
    supporting citations, insufficient-evidence responses
    or a blocked response requiring engineering review.

    Do not use it to search historical investigation
    records, vehicle complaints, recalls or create cases.
    """

    try:

        from performance_timing import timed_call

        chain = timed_call("knowledge.get_chain", get_rag_chain)

        result = timed_call("knowledge.invoke", chain.invoke,
            question,
            config={
                "tags": [
                    "agent-tool",
                    "knowledge-search"
                ],

                "metadata": {
                    "tool_version": TOOL_VERSION
                }
            }
        )

        if not isinstance(result, dict):

            raise TypeError(
                "Invalid RAG response."
            )

        return result

    except Exception as error:

        logger.error(
            "Knowledge search failed: %s",
            type(error).__name__
        )

        return build_tool_failure()
