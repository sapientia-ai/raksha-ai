
"""
Standalone validation tests for automotive
Pydantic response schemas.

No LLM invocation required.
No vector database required.
"""

import json

from copy import deepcopy

from pydantic import ValidationError

from response_schema import (
    AutomotiveRAGResponse,
    SCHEMA_VERSION
)


# ==========================================
# 1. VALID SAMPLE RESPONSE
# ==========================================

VALID_RESPONSE = {

    "status": "partial",

    "summary": (
        "The sample evidence specifies an "
        "initial secondary braking test speed "
        "of 60 km/h for category M2 vehicles."
    ),

    "applicable_standards": [
        {
            "standard_id": "AIS-150",

            "role": "primary",

            "title": None,

            "vehicle_categories": ["M2"],

            "applicability": (
                "Secondary braking requirements "
                "for the vehicle category "
                "represented in the sample."
            ),

            "evidence_ids": ["E1"]
        }
    ],

    "technical_claims": [
        {
            "requirement": (
                "Initial test speed for "
                "category M2 is 60 km/h."
            ),

            "standard_id": "AIS-150",

            "clause": "C-2.2.4",

            "vehicle_categories": ["M2"],

            "engineering_values": [
                {
                    "quantity": "Initial test speed",

                    "value": 60,

                    "unit": "km/h",

                    "operator": "equal",

                    "conditions": [
                        "Secondary braking test"
                    ]
                }
            ],

            "conditions": [],

            "requires_source_verification": False,

            "evidence_ids": ["E1"]
        }
    ],

    "limitations": [
        "This sample covers only one vehicle category."
    ],

    "clarification_questions": [],

    "recommended_next_steps": [
        "Verify requirements against the original standard."
    ]
}


# ==========================================
# 2. TEST EXECUTION HELPER
# ==========================================

def run_test(
    test_name: str,
    payload: dict,
    expected_valid: bool
) -> bool:

    print("\n" + "=" * 70)

    print("TEST:", test_name)

    try:

        response = AutomotiveRAGResponse.model_validate(
            payload
        )

        actual_valid = True

        print("Schema validation: ACCEPTED")

        if expected_valid:

            print(
                response.model_dump_json(
                    indent=2
                )
            )

    except ValidationError as error:

        actual_valid = False

        print("Schema validation: REJECTED")

        for item in error.errors():

            print(
                "Field:",
                item["loc"]
            )

            print(
                "Reason:",
                item["msg"]
            )

    passed = actual_valid == expected_valid

    print(
        "TEST RESULT:",
        "PASS" if passed else "FAIL"
    )

    return passed


# ==========================================
# 3. TEST CASES
# ==========================================

def main():

    print("AUTOMOTIVE RESPONSE SCHEMA TEST")

    print("Schema version:", SCHEMA_VERSION)

    results = []


    # T1: Valid structured response.

    results.append(
        run_test(
            "T1 - Valid partial response",
            deepcopy(VALID_RESPONSE),
            True
        )
    )


    # T2: Invalid evidence ID format.

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "evidence_ids"
    ] = ["[E1]"]

    results.append(
        run_test(
            "T2 - Invalid evidence ID format",
            payload,
            False
        )
    )


    # T3: Missing evidence citations.

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "evidence_ids"
    ] = []

    results.append(
        run_test(
            "T3 - Missing evidence IDs",
            payload,
            False
        )
    )


    # T4: Invalid numerical value.

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "engineering_values"
    ][0]["value"] = "sixty km/h"

    results.append(
        run_test(
            "T4 - Invalid numerical value",
            payload,
            False
        )
    )


    # T5: Unsupported response status.

    payload = deepcopy(VALID_RESPONSE)

    payload["status"] = "success"

    results.append(
        run_test(
            "T5 - Invalid response status",
            payload,
            False
        )
    )


    # T6: Undeclared standard.

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "standard_id"
    ] = "AIS-9999"

    results.append(
        run_test(
            "T6 - Undeclared standard reference",
            payload,
            False
        )
    )


    # T7: Partial response without limitations.

    payload = deepcopy(VALID_RESPONSE)

    payload["limitations"] = []

    results.append(
        run_test(
            "T7 - Missing limitations",
            payload,
            False
        )
    )


    # T8: Valid insufficient evidence response.

    payload = {

        "status": "insufficient_evidence",

        "summary": (
            "No relevant evidence is available."
        ),

        "applicable_standards": [],

        "technical_claims": [],

        "limitations": [
            "No relevant automotive passages were found."
        ],

        "clarification_questions": [],

        "recommended_next_steps": []
    }

    results.append(
        run_test(
            "T8 - Valid insufficient evidence response",
            payload,
            True
        )
    )


    # T9: Clarification status without questions.

    payload = deepcopy(VALID_RESPONSE)

    payload["status"] = "clarification_required"

    payload["clarification_questions"] = []

    results.append(
        run_test(
            "T9 - Missing clarification question",
            payload,
            False
        )
    )


    # T10: Unexpected LLM-generated field.

    payload = deepcopy(VALID_RESPONSE)

    payload["source_url"] = "invented-source"

    results.append(
        run_test(
            "T10 - Unexpected field",
            payload,
            False
        )
    )


    # T11: Unresolved source verification
    # incorrectly marked as answered.

    payload = deepcopy(VALID_RESPONSE)

    payload["status"] = "answered"

    payload["technical_claims"][0][
        "requires_source_verification"
    ] = True

    results.append(
        run_test(
            "T11 - Unresolved source verification",
            payload,
            False
        )
    )


    # T12: Structurally valid but unknown evidence.
    # This MUST pass schema validation.
    # Evidence existence is checked later.

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "evidence_ids"
    ] = ["E999"]

    results.append(
        run_test(
            "T12 - Unknown evidence ID boundary test",
            payload,
            True
        )
    )


    # ======================================
    # 4. FINAL SUMMARY
    # ======================================

    passed = sum(results)

    total = len(results)

    failed = total - passed

    summary = {
        "schema_version": SCHEMA_VERSION,
        "total_tests": total,
        "passed_tests": passed,
        "failed_tests": failed,
        "pass_rate": passed / total
    }

    print("\nSCHEMA VALIDATION SUMMARY")

    print("=" * 70)

    print(
        json.dumps(
            summary,
            indent=4
        )
    )

    if failed:

        raise SystemExit(1)


if __name__ == "__main__":
    main()
