
"""
Unit and integration tests for the LCEL RAG chain.

No LLM inference or vector database required.
"""

import json

from copy import deepcopy

from pydantic import ValidationError

from rag_chain import (
    AutomotiveRAGChain,
    MAX_QUESTION_CHARS
)

from validated_generation import (
    AutomotiveValidatedGenerator
)

from validated_generation_test import (
    BASE_RESULT,
    MockStructuredGenerator
)


# ==========================================
# 1. MOCK PIPELINE FAILURE
# ==========================================

class FailingPipeline:

    def generate(self, question):

        raise RuntimeError(
            "Simulated internal pipeline failure"
        )


class MalformedPipeline:

    def generate(self, question):

        return None


class InconsistentReleasePipeline:

    def generate(self, question):

        return {
            "status": "human_review_required",

            "automatic_release_allowed": False,

            "release_status": "blocked",

            "evidence_validation_status": "failed",

            "public_response": {
                "status": "released",

                "response": {
                    "summary": "Unvalidated content"
                },

                "citations": [
                    {"evidence_id": "E999"}
                ]
            }
        }


# ==========================================
# 2. MOCK CHAIN FACTORY
# ==========================================

def create_mock_chain(
    generation_result=None
):

    if generation_result is None:

        generation_result = deepcopy(
            BASE_RESULT
        )

    generator = MockStructuredGenerator(
        generation_result
    )

    pipeline = AutomotiveValidatedGenerator(
        generator=generator
    )

    return AutomotiveRAGChain(
        pipeline=pipeline
    )


# ==========================================
# 3. TEST REPORTING
# ==========================================

def record_test(
    results,
    name,
    passed
):

    passed = bool(passed)

    results.append(passed)

    print("\n" + "=" * 70)

    print("TEST:", name)

    print(
        "TEST RESULT:",
        "PASS" if passed else "FAIL"
    )


def expect_validation_error(
    chain,
    payload
):

    try:

        chain.get_public_chain().invoke(
            payload
        )

    except ValidationError:

        return True

    return False


# ==========================================
# 4. MAIN TEST EXECUTION
# ==========================================

def main():

    results = []

    chain = create_mock_chain()


    # --------------------------------------
    # T1: Public chain invocation
    # --------------------------------------

    response = chain.invoke(
        "Synthetic braking requirements"
    )

    record_test(
        results,
        "T1 - Public chain invocation",
        response["status"] == "released"
        and response["response"] is not None
        and response["validation_status"] == "passed"
    )


    # --------------------------------------
    # T2: Internal chain invocation
    # --------------------------------------

    response = chain.invoke_internal(
        "Synthetic braking requirements"
    )

    record_test(
        results,
        "T2 - Internal chain invocation",
        response["status"] == "validated_response"
        and "validation_report" in response
        and "structured_response" in response
        and "generation_context" in response
        and "public_response" in response
    )


    # --------------------------------------
    # T3: Public output isolation
    # --------------------------------------

    response = chain.invoke(
        "Synthetic braking requirements"
    )

    restricted_fields = {
        "raw_response",
        "generation_context",
        "retrieved_documents",
        "validation_report",
        "structured_response",
        "parsing_error",
        "error_type",
        "provider_statistics"
    }

    record_test(
        results,
        "T3 - Internal fields not exposed",
        not restricted_fields.intersection(
            response.keys()
        )
    )


    # --------------------------------------
    # T4: Invalid evidence blocked
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload["structured_response"][
        "technical_claims"
    ][0]["evidence_ids"] = ["E999"]

    blocked_chain = create_mock_chain(
        payload
    )

    response = blocked_chain.invoke(
        "Synthetic invalid evidence question"
    )

    record_test(
        results,
        "T4 - Invalid evidence blocked",
        response["status"] == "blocked"
        and response["response"] is None
        and response["citations"] == []
        and response["validation_status"] == "failed"
    )


    # --------------------------------------
    # T5: Warning-only response blocked
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload["structured_response"][
        "technical_claims"
    ][0]["engineering_values"][0]["value"] = 600

    warning_chain = create_mock_chain(
        payload
    )

    response = warning_chain.invoke(
        "Synthetic unsupported value question"
    )

    record_test(
        results,
        "T5 - Warning-only response blocked",
        response["status"] == "blocked"
        and response["response"] is None
        and response["validation_status"]
        == "passed_with_warnings"
    )


    # --------------------------------------
    # T6: Empty input rejected
    # --------------------------------------

    record_test(
        results,
        "T6 - Empty question rejected",
        expect_validation_error(
            chain,
            {"question": ""}
        )
    )


    # --------------------------------------
    # T7: Whitespace input rejected
    # --------------------------------------

    record_test(
        results,
        "T7 - Whitespace question rejected",
        expect_validation_error(
            chain,
            {"question": "   "}
        )
    )


    # --------------------------------------
    # T8: Oversized question rejected
    # --------------------------------------

    record_test(
        results,
        "T8 - Oversized question rejected",
        expect_validation_error(
            chain,
            {
                "question": (
                    "A" * (MAX_QUESTION_CHARS + 1)
                )
            }
        )
    )


    # --------------------------------------
    # T9: Unexpected input fields rejected
    # --------------------------------------

    record_test(
        results,
        "T9 - Unexpected fields rejected",
        expect_validation_error(
            chain,
            {
                "question": "Synthetic question",
                "bypass_validation": True
            }
        )
    )


    # --------------------------------------
    # T10: Invalid control character
    # --------------------------------------

    record_test(
        results,
        "T10 - Invalid control character",
        expect_validation_error(
            chain,
            {
                "question": "Invalid\x00question"
            }
        )
    )


    # --------------------------------------
    # T11: Pipeline exception fails closed
    # --------------------------------------

    failing_chain = AutomotiveRAGChain(
        pipeline=FailingPipeline()
    )

    response = failing_chain.invoke(
        "Synthetic question"
    )

    record_test(
        results,
        "T11 - Pipeline exception blocked",
        response["status"] == "blocked"
        and response["response"] is None
        and "error_type" not in response
    )


    # --------------------------------------
    # T12: Malformed pipeline result
    # --------------------------------------

    malformed_chain = AutomotiveRAGChain(
        pipeline=MalformedPipeline()
    )

    response = malformed_chain.invoke(
        "Synthetic question"
    )

    record_test(
        results,
        "T12 - Malformed result blocked",
        response["status"] == "blocked"
        and response["response"] is None
    )


    # --------------------------------------
    # T13: Inconsistent release metadata
    # --------------------------------------

    inconsistent_chain = AutomotiveRAGChain(
        pipeline=InconsistentReleasePipeline()
    )

    response = inconsistent_chain.invoke(
        "Synthetic question"
    )

    record_test(
        results,
        "T13 - Inconsistent release blocked",
        response["status"] == "blocked"
        and response["response"] is None
        and response["citations"] == []
    )


    # --------------------------------------
    # T14: Runnable configuration
    # --------------------------------------

    response = chain.invoke(
        "Synthetic question",
        config={
            "tags": ["unit-test"],
            "metadata": {
                "experiment_id": "T14"
            }
        }
    )

    record_test(
        results,
        "T14 - Runnable configuration",
        response["status"] == "released"
    )


    # --------------------------------------
    # T15: LCEL batch execution
    # --------------------------------------

    responses = chain.get_public_chain().batch(
        [
            {"question": "Question 1"},
            {"question": "Question 2"},
            {"question": "Question 3"}
        ],
        config={
            "max_concurrency": 1
        }
    )

    record_test(
        results,
        "T15 - Batch execution",
        len(responses) == 3
        and all(
            response["status"] == "released"
            for response in responses
        )
    )


    # --------------------------------------
    # T16: Safe deterministic abstention
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload.update(
        {
            "status": "no_results",

            "answer_status": (
                "insufficient_evidence"
            ),

            "structured_response": {
                "status": "insufficient_evidence",

                "summary": (
                    "No relevant evidence available."
                ),

                "applicable_standards": [],

                "technical_claims": [],

                "limitations": [
                    "No relevant passages retrieved."
                ],

                "clarification_questions": [],

                "recommended_next_steps": []
            },

            "citations": [],

            "generation_context": "",

            "llm_called": False
        }
    )

    abstention_chain = create_mock_chain(
        payload
    )

    response = abstention_chain.invoke(
        "Unknown standard"
    )

    record_test(
        results,
        "T16 - Safe abstention released",
        response["status"] == "released"
        and response["answer_status"]
        == "insufficient_evidence"
        and response["validation_status"]
        == "not_applicable"
    )


    # ======================================
    # 5. FINAL SUMMARY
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

    print("LCEL RAG CHAIN TEST SUMMARY")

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
