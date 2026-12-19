
"""
Integration tests for validated generation.

No LLM, embeddings or vector database required.
"""

import json

from copy import deepcopy

from validated_generation import (
    AutomotiveValidatedGenerator
)

from response_validator_test import (
    VALID_RESPONSE,
    CITATIONS,
    CONTEXT
)


# ==========================================
# 1. MOCK STRUCTURED GENERATOR
# ==========================================

class MockStructuredGenerator:

    def __init__(self, result):

        self.result = result

        self.call_count = 0

    def generate(self, question):

        self.call_count += 1

        result = deepcopy(self.result)

        result["question"] = question

        return result


# ==========================================
# 2. MOCK VALIDATOR FAILURE
# ==========================================

class FailingValidator:

    def validate(self, **kwargs):

        raise RuntimeError(
            "Simulated validation failure"
        )


# ==========================================
# 3. BASE GENERATION RESULT
# ==========================================

BASE_RESULT = {
    "status": "structured_generated_unvalidated",

    "answer_status": "answered",

    "schema_validation_passed": True,

    "structured_response": VALID_RESPONSE,

    "citations": CITATIONS,

    "generation_context": CONTEXT,

    "llm_called": True,

    "total_ms": 1000.0
}


# ==========================================
# 4. TEST HELPER
# ==========================================

def run_test(
    name,
    generation_result,
    expected_status,
    expected_release,
    expected_validation,
    validator=None
):

    mock_generator = MockStructuredGenerator(
        generation_result
    )

    pipeline = AutomotiveValidatedGenerator(
        generator=mock_generator,
        validator=validator
    )

    result = pipeline.generate(
        "Synthetic automotive engineering question"
    )

    public = result["public_response"]

    passed = (
        result["status"] == expected_status

        and result["automatic_release_allowed"]
        == expected_release

        and result["evidence_validation_status"]
        == expected_validation

        and mock_generator.call_count == 1
    )

    # Verify the public response does not
    # expose blocked engineering claims.

    if not expected_release:

        passed = (
            passed
            and public["status"] == "blocked"
            and public["response"] is None
            and public["citations"] == []
        )

    else:

        passed = (
            passed
            and public["status"] == "released"
            and public["response"] is not None
        )

    print("\n" + "=" * 70)

    print("TEST:", name)

    print(
        "Pipeline status:",
        result["status"]
    )

    print(
        "Validation status:",
        result["evidence_validation_status"]
    )

    print(
        "Release allowed:",
        result["automatic_release_allowed"]
    )

    print(
        "Validation latency:",
        f"{result['validation_ms']:.3f} ms"
    )

    print(
        "TEST RESULT:",
        "PASS" if passed else "FAIL"
    )

    return passed


# ==========================================
# 5. MAIN TEST EXECUTION
# ==========================================

def main():

    results = []


    # --------------------------------------
    # T1: Valid response
    # --------------------------------------

    results.append(
        run_test(
            "T1 - Valid response released",
            deepcopy(BASE_RESULT),
            "validated_response",
            True,
            "passed"
        )
    )


    # --------------------------------------
    # T2: Unknown evidence ID
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload["structured_response"][
        "technical_claims"
    ][0]["evidence_ids"] = ["E999"]

    results.append(
        run_test(
            "T2 - Invalid evidence blocked",
            payload,
            "human_review_required",
            False,
            "failed"
        )
    )


    # --------------------------------------
    # T3: Warning-only response
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload["structured_response"][
        "technical_claims"
    ][0]["engineering_values"][0]["value"] = 600

    results.append(
        run_test(
            "T3 - Warning-only response blocked",
            payload,
            "human_review_required",
            False,
            "passed_with_warnings"
        )
    )


    # --------------------------------------
    # T4: Source verification required
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    response = payload["structured_response"]

    response["status"] = "partial"

    response["limitations"] = [
        "Original source requires verification."
    ]

    response["technical_claims"][0][
        "requires_source_verification"
    ] = True

    payload["answer_status"] = "partial"

    results.append(
        run_test(
            "T4 - Source verification review",
            payload,
            "human_review_required",
            False,
            "review_required"
        )
    )


    # --------------------------------------
    # T5: Deterministic abstention
    # --------------------------------------

    abstention = {
        "status": "insufficient_evidence",

        "summary": "No relevant evidence available.",

        "applicable_standards": [],

        "technical_claims": [],

        "limitations": [
            "No relevant passages retrieved."
        ],

        "clarification_questions": [],

        "recommended_next_steps": []
    }

    payload = deepcopy(BASE_RESULT)

    payload.update(
        {
            "status": "no_results",

            "answer_status": (
                "insufficient_evidence"
            ),

            "structured_response": abstention,

            "citations": [],

            "generation_context": "",

            "llm_called": False
        }
    )

    results.append(
        run_test(
            "T5 - Safe abstention released",
            payload,
            "safe_abstention",
            True,
            "not_applicable"
        )
    )


    # --------------------------------------
    # T6: Over-abstention
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload["structured_response"] = deepcopy(
        abstention
    )

    payload["answer_status"] = (
        "insufficient_evidence"
    )

    results.append(
        run_test(
            "T6 - Possible over-abstention blocked",
            payload,
            "human_review_required",
            False,
            "review_required"
        )
    )


    # --------------------------------------
    # T7: Schema validation failure
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload["status"] = (
        "schema_validation_failed"
    )

    payload["schema_validation_passed"] = False

    payload["structured_response"] = None

    results.append(
        run_test(
            "T7 - Schema failure blocked",
            payload,
            "generation_failed",
            False,
            "not_performed"
        )
    )


    # --------------------------------------
    # T8: Truncated generation
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload["status"] = "generation_truncated"

    payload["schema_validation_passed"] = False

    payload["structured_response"] = None

    results.append(
        run_test(
            "T8 - Truncated response blocked",
            payload,
            "generation_failed",
            False,
            "not_performed"
        )
    )


    # --------------------------------------
    # T9: Validator runtime exception
    # --------------------------------------

    results.append(
        run_test(
            "T9 - Validator exception fails closed",
            deepcopy(BASE_RESULT),
            "validation_error",
            False,
            "validation_error",
            validator=FailingValidator()
        )
    )


    # --------------------------------------
    # T10: Inconsistent generation status
    # --------------------------------------

    payload = deepcopy(BASE_RESULT)

    payload["status"] = "generation_error"

    # Intentionally retain schema_valid=True
    # to test inconsistent upstream metadata.

    results.append(
        run_test(
            "T10 - Inconsistent generation blocked",
            payload,
            "generation_failed",
            False,
            "not_performed"
        )
    )


    # ======================================
    # 6. FINAL SUMMARY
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

    print("VALIDATED GENERATION TEST SUMMARY")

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
