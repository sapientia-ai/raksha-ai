
"""
Unit tests for automotive LangChain tools.

No LLM inference or vector database required.
"""

import json

from unittest.mock import patch

from pydantic import ValidationError

from tools.knowledge_search_tool import (
    automotive_knowledge_search
)

from tools.tool_registry import (
    get_tools,
    is_tool_allowed
)

from tools.tool_executor import (
    AutomotiveToolExecutor
)


# ==========================================
# 1. MOCK PUBLIC RESPONSE
# ==========================================

MOCK_RESPONSE = {
    "status": "released",

    "answer_status": "answered",

    "response": {
        "summary": "Synthetic engineering result."
    },

    "citations": [],

    "validation_status": "passed",

    "semantic_verification": "not_performed",

    "regulatory_compliance_verified": False
}


# ==========================================
# 2. MOCK RAG CHAIN
# ==========================================

class MockRAGChain:

    def __init__(self):

        self.call_count = 0

    def invoke(self, question, config=None):

        self.call_count += 1

        return MOCK_RESPONSE.copy()


class FailingRAGChain:

    def invoke(self, question, config=None):

        raise RuntimeError(
            "Synthetic RAG failure."
        )


# ==========================================
# 3. TEST HELPERS
# ==========================================

def record_test(results, name, passed):

    passed = bool(passed)

    results.append(passed)

    print(
        f"{name}: "
        f"{'PASS' if passed else 'FAIL'}"
    )


def make_tool_call(
    name="automotive_knowledge_search",
    args=None,
    call_id="test_call_001"
):

    if args is None:

        args = {
            "question": "Synthetic question"
        }

    return {
        "name": name,
        "args": args,
        "id": call_id,
        "type": "tool_call"
    }


def expect_validation_error(arguments):

    try:

        automotive_knowledge_search.invoke(
            arguments
        )

    except ValidationError:

        return True

    return False


# ==========================================
# 4. MAIN TESTS
# ==========================================

def main():

    results = []

    executor = AutomotiveToolExecutor()

    mock_rag = MockRAGChain()


    # --------------------------------------
    # T1: Tool registration
    # --------------------------------------

    record_test(
        results,

        "T1 - Tool registered",

        is_tool_allowed(
            "automotive_knowledge_search"
        )
    )


    # --------------------------------------
    # T2: Tool metadata
    # --------------------------------------

    record_test(
        results,

        "T2 - Tool metadata",

        automotive_knowledge_search.name
        == "automotive_knowledge_search"

        and bool(
            automotive_knowledge_search.description
        )
    )


    # --------------------------------------
    # T3: Tool discovery
    # --------------------------------------

    record_test(
        results,

        "T3 - Tool discovery",

        len(get_tools()) == 1
    )


    # --------------------------------------
    # T4: Direct tool invocation
    # --------------------------------------

    with patch(
        "tools.knowledge_search_tool.get_rag_chain",
        return_value=mock_rag
    ):

        response = automotive_knowledge_search.invoke(
            {
                "question": "Synthetic question"
            }
        )

    record_test(
        results,

        "T4 - Direct invocation",

        response["status"] == "released"
        and mock_rag.call_count == 1
    )


    # --------------------------------------
    # T5: Empty question
    # --------------------------------------

    record_test(
        results,

        "T5 - Empty question rejected",

        expect_validation_error(
            {"question": ""}
        )
    )


    # --------------------------------------
    # T6: Unexpected argument
    # --------------------------------------

    record_test(
        results,

        "T6 - Extra argument rejected",

        expect_validation_error(
            {
                "question": "Synthetic question",
                "bypass_validation": True
            }
        )
    )


    # --------------------------------------
    # T7: Unknown tool
    # --------------------------------------

    result = executor.execute(
    make_tool_call(
        name="unregistered_tool"
    ),
    original_question="Explain AIS-150."
)

    record_test(
        results,

        "T7 - Unknown tool rejected",

        result["execution_status"] == "rejected"

        and result["result"]["error_code"]
        == "TOOL_NOT_ALLOWED"
    )


    # --------------------------------------
    # T8: Invalid arguments
    # --------------------------------------

    result = executor.execute(
    make_tool_call(
        args="invalid arguments"
    ),
    original_question="Explain AIS-150."
)

    record_test(
        results,

        "T8 - Invalid argument type rejected",

        result["execution_status"] == "rejected"
    )


    # --------------------------------------
    # T9: Executor invocation
    # --------------------------------------

    with patch(
    "tools.knowledge_search_tool.get_rag_chain",
    return_value=mock_rag
):

     result = executor.execute(
        make_tool_call(
            args={
                "question": "Explain AIS-150."
            }
        ),
        original_question="Explain AIS-150."
    )

    record_test(
        results,

        "T9 - Executor invocation",

        result["execution_status"] == "completed"

        and result["result"]["status"]
        == "released"
    )


    # --------------------------------------
    # T10: ToolMessage correlation
    # --------------------------------------

    record_test(
        results,

        "T10 - ToolMessage correlation",

        result["tool_message"].tool_call_id
        == "test_call_001"
    )


    # --------------------------------------
    # T11: ToolMessage content
    # --------------------------------------

    record_test(
        results,

        "T11 - ToolMessage content",

        json.loads(
            result["tool_message"].content
        ) == result["result"]
    )


    # --------------------------------------
    # T12: RAG failure handling
    # --------------------------------------

    with patch(
        "tools.knowledge_search_tool.get_rag_chain",
        return_value=FailingRAGChain()
    ):

        result = executor.execute(
        make_tool_call(
            args={
                "question": "Explain AIS-150."
            }
        ),
        original_question="Explain AIS-150."
    )

    record_test(
        results,

        "T12 - RAG failure safely blocked",

        result["result"]["status"] == "blocked"

        and result["result"]["response"] is None
    )


    # --------------------------------------
    # T13: Executor schema validation
    # --------------------------------------

    result = executor.execute(
    make_tool_call(
        args={"question": ""}
    ),
    original_question="Explain AIS-150."
)

    record_test(
     results,

    "T13 - Empty tool question rejected",

    result["execution_status"] == "rejected"

    and result["result"]["error_code"]
    == "TOOL_INTENT_REJECTED"
)


    # --------------------------------------
    # T14: Missing call ID
    # --------------------------------------

    try:

        executor.execute(
            make_tool_call(
                call_id=None
            ),
            original_question="Explain AIS-150."
        )

        passed = False

    except ValueError:

        passed = True

    record_test(
        results,

        "T14 - Missing call ID rejected",

        passed
    )


    # ======================================
    # FINAL SUMMARY
    # ======================================

    total = len(results)

    passed = sum(results)

    summary = {
        "total_tests": total,

        "passed_tests": passed,

        "failed_tests": total - passed,

        "pass_rate": passed / total
    }

    print("\n" + "=" * 70)

    print("LANGCHAIN TOOL TEST SUMMARY")

    print("=" * 70)

    print(
        json.dumps(
            summary,
            indent=4
        )
    )

    if passed != total:

        raise SystemExit(1)


if __name__ == "__main__":

    main()
