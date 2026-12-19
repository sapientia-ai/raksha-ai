
"""
Unit tests for deterministic response validation.

Project:
    Automotive Engineering Issue Investigation Agent

Compatible validator version:
    1.1.0

Test coverage:
    - 16 original validation tests
    - 8 vehicle-category regression tests

Total: 24 tests

Uses synthetic evidence.
No LLM, embeddings or vector database required.
"""

import json

from copy import deepcopy

from response_validator import (
    AutomotiveResponseValidator,
    contains_vehicle_category
)


# ==========================================
# 1. SYNTHETIC EVIDENCE
# ==========================================

CITATIONS = [
    {
        "evidence_id": "E1",
        "ais_code": "AIS-150",
        "title": "Synthetic braking test evidence"
    }
]


CONTEXT_BLOCKS = [
    {
        "evidence_id": "E1",
        "standard": "AIS-150",
        "passage": (
            "C-2.2.4 Secondary braking test. "
            "The initial test speed for category "
            "M2 vehicles is 60 km/h."
        )
    }
]


CONTEXT = json.dumps(CONTEXT_BLOCKS)


# ==========================================
# 2. VALID STRUCTURED RESPONSE
# ==========================================

VALID_RESPONSE = {
    "status": "answered",

    "summary": (
        "The initial test speed for M2 "
        "vehicles is 60 km/h."
    ),

    "applicable_standards": [
        {
            "standard_id": "AIS-150",
            "role": "primary",
            "title": None,
            "vehicle_categories": ["M2"],
            "applicability": (
                "Synthetic secondary braking test."
            ),
            "evidence_ids": ["E1"]
        }
    ],

    "technical_claims": [
        {
            "requirement": (
                "Initial test speed is 60 km/h."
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
                    "conditions": []
                }
            ],

            "conditions": [],

            "requires_source_verification": False,

            "evidence_ids": ["E1"]
        }
    ],

    "limitations": [],

    "clarification_questions": [],

    "recommended_next_steps": []
}


# ==========================================
# 3. VALIDATION TEST HELPER
# ==========================================

def run_test(
    validator,
    name,
    response,
    expected_status,
    expected_rules=None,
    citations=None,
    context=None
):

    citations = (
        CITATIONS
        if citations is None
        else citations
    )

    context = (
        CONTEXT
        if context is None
        else context
    )

    report = validator.validate(
        response=response,
        citations=citations,
        generation_context=context
    )

    actual_rules = {
        issue["rule_id"]
        for issue in report["issues"]
    }

    expected_rules = set(
        expected_rules or []
    )

    passed = (
        report["validation_status"]
        == expected_status
        and expected_rules.issubset(actual_rules)
    )

    print("\n" + "=" * 70)

    print("TEST:", name)

    print(
        "Expected status:",
        expected_status
    )

    print(
        "Actual status:",
        report["validation_status"]
    )

    print(
        "Detected rules:",
        sorted(actual_rules)
    )

    for issue in report["issues"]:

        print(
            f"[{issue['rule_id']}] "
            f"{issue['severity']}: "
            f"{issue['message']}"
        )

    print(
        "TEST RESULT:",
        "PASS" if passed else "FAIL"
    )

    return passed


# ==========================================
# 4. VEHICLE CATEGORY REGRESSION TESTS
# ==========================================

def run_category_regression_tests():
    """
    Test vehicle-category detection after
    category-specific PDF text normalization.

    Returns:
        list[bool]: Individual test outcomes.
    """

    cases = [
        (
            "T17 - Normal category",
            "M2: 60 km/h",
            "M2",
            True
        ),
        (
            "T18 - Concatenated M3",
            "60 km/hM3: 60 km/h",
            "M3",
            True
        ),
        (
            "T19 - Concatenated N2",
            "70 km/hN2: 50 km/h",
            "N2",
            True
        ),
        (
            "T20 - Concatenated N3",
            "50 km/hN3: 40 km/h",
            "N3",
            True
        ),
        (
            "T21 - False substring match",
            "M20",
            "M2",
            False
        ),
        (
            "T22 - Unsupported category expansion",
            "Category N",
            "N1",
            False
        ),
        (
            "T23 - Ambiguous equation",
            "M30.15 v",
            "M3",
            False
        ),
        (
            "T24 - Embedded category",
            "XM3",
            "M3",
            False
        )
    ]

    results = []

    print("\n" + "=" * 70)
    print("VEHICLE CATEGORY REGRESSION TESTS")
    print("=" * 70)

    for name, text, category, expected in cases:

        actual = contains_vehicle_category(
            text,
            category
        )

        passed = actual == expected

        print("\n" + "=" * 70)

        print("TEST:", name)
        print("Text:", text)
        print("Category:", category)
        print("Expected:", expected)
        print("Actual:", actual)

        print(
            "TEST RESULT:",
            "PASS" if passed else "FAIL"
        )

        results.append(passed)

    return results


# ==========================================
# 5. MAIN TEST EXECUTION
# ==========================================

def main():

    validator = AutomotiveResponseValidator()

    results = []

    print("=" * 70)
    print("AUTOMOTIVE RESPONSE VALIDATOR TESTS")
    print("=" * 70)

    print(
        "Validator version:",
        validator.version
    )


    # --------------------------------------
    # T1: Valid response
    # --------------------------------------

    results.append(
        run_test(
            validator,
            "T1 - Valid response",
            deepcopy(VALID_RESPONSE),
            "passed"
        )
    )


    # --------------------------------------
    # T2: Unknown evidence ID
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "evidence_ids"
    ] = ["E999"]

    results.append(
        run_test(
            validator,
            "T2 - Unknown evidence ID",
            payload,
            "failed",
            ["V001", "V010"]
        )
    )


    # --------------------------------------
    # T3: Duplicate standard declaration
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["applicable_standards"].append(
        deepcopy(
            payload["applicable_standards"][0]
        )
    )

    results.append(
        run_test(
            validator,
            "T3 - Duplicate standard",
            payload,
            "passed_with_warnings",
            ["V002"]
        )
    )


    # --------------------------------------
    # T4: Incorrect primary standard
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["applicable_standards"][0][
        "standard_id"
    ] = "AIS-185"

    payload["technical_claims"][0][
        "standard_id"
    ] = "AIS-185"

    results.append(
        run_test(
            validator,
            "T4 - Incorrect primary standard",
            payload,
            "failed",
            ["V003", "V011"]
        )
    )


    # --------------------------------------
    # T5: Unsupported referenced standard
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    referenced = deepcopy(
        payload["applicable_standards"][0]
    )

    referenced["standard_id"] = "AIS-9999"

    referenced["role"] = "referenced"

    payload["applicable_standards"].append(
        referenced
    )

    results.append(
        run_test(
            validator,
            "T5 - Unsupported referenced standard",
            payload,
            "failed",
            ["V004"]
        )
    )


    # --------------------------------------
    # T6: Clause not found
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "clause"
    ] = "C-9.9.9"

    results.append(
        run_test(
            validator,
            "T6 - Missing clause",
            payload,
            "passed_with_warnings",
            ["V005"]
        )
    )


    # --------------------------------------
    # T7: Mathematical expression in unit
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "engineering_values"
    ][0]["unit"] = "v + (2v^2/130)"

    results.append(
        run_test(
            validator,
            "T7 - Invalid engineering unit",
            payload,
            "failed",
            ["V006"]
        )
    )


    # --------------------------------------
    # T8: Unsupported numerical value
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "engineering_values"
    ][0]["value"] = 600

    results.append(
        run_test(
            validator,
            "T8 - Unsupported numerical value",
            payload,
            "passed_with_warnings",
            ["V007"]
        )
    )


    # --------------------------------------
    # T9: Unsupported vehicle category
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["technical_claims"][0][
        "vehicle_categories"
    ] = ["N3"]

    results.append(
        run_test(
            validator,
            "T9 - Unsupported vehicle category",
            payload,
            "passed_with_warnings",
            ["V008"]
        )
    )


    # --------------------------------------
    # T10: Explicit source verification
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["status"] = "partial"

    payload["limitations"] = [
        "Original equation requires verification."
    ]

    payload["technical_claims"][0][
        "requires_source_verification"
    ] = True

    results.append(
        run_test(
            validator,
            "T10 - Source verification required",
            payload,
            "review_required",
            ["V009"]
        )
    )


    # --------------------------------------
    # T11: Incorrect clause ownership
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["applicable_standards"][0][
        "standard_id"
    ] = "AIS-151:2018"

    payload["applicable_standards"][0][
        "role"
    ] = "referenced"

    payload["technical_claims"][0][
        "standard_id"
    ] = "AIS-151:2018"

    payload["technical_claims"][0][
        "clause"
    ] = "4.1.7"

    payload["technical_claims"][0][
        "vehicle_categories"
    ] = []

    payload["technical_claims"][0][
        "engineering_values"
    ] = []

    citations = [
        {
            "evidence_id": "E1",
            "ais_code": "AIS-185",
            "title": "Synthetic AEBS evidence"
        }
    ]

    context = json.dumps(
        [
            {
                "evidence_id": "E1",
                "standard": "AIS-185",
                "passage": (
                    "4.1.7 Braking requirements "
                    "refer to AIS-151:2018."
                )
            }
        ]
    )

    results.append(
        run_test(
            validator,
            "T11 - Incorrect clause ownership",
            payload,
            "failed",
            ["V011"],
            citations=citations,
            context=context
        )
    )


    # --------------------------------------
    # T12: Unverified standard year
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    payload["applicable_standards"][0][
        "standard_id"
    ] = "AIS-150:2099"

    payload["technical_claims"][0][
        "standard_id"
    ] = "AIS-150:2099"

    results.append(
        run_test(
            validator,
            "T12 - Unverified standard year",
            payload,
            "passed_with_warnings",
            ["V012"]
        )
    )


    # --------------------------------------
    # T13: Context registry mismatch
    # --------------------------------------

    results.append(
        run_test(
            validator,
            "T13 - Context registry mismatch",
            deepcopy(VALID_RESPONSE),
            "failed",
            ["V013"],
            context="[]"
        )
    )


    # --------------------------------------
    # T14: Valid deterministic abstention
    # --------------------------------------

    abstention = {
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
    }

    results.append(
        run_test(
            validator,
            "T14 - Deterministic abstention",
            deepcopy(abstention),
            "not_applicable",
            citations=[],
            context=""
        )
    )


    # --------------------------------------
    # T15: Possible excessive abstention
    # --------------------------------------

    results.append(
        run_test(
            validator,
            "T15 - Abstention with available evidence",
            deepcopy(abstention),
            "review_required",
            ["V014"]
        )
    )


    # --------------------------------------
    # T16: Potential equation corruption
    # --------------------------------------

    payload = deepcopy(VALID_RESPONSE)

    context_blocks = deepcopy(
        CONTEXT_BLOCKS
    )

    context_blocks[0]["passage"] += (
        " Category M2, M30.15 v + (2v2/130)"
    )

    results.append(
        run_test(
            validator,
            "T16 - Potential equation corruption",
            payload,
            "failed",
            ["V009", "V010"],
            context=json.dumps(context_blocks)
        )
    )


    # ======================================
    # 6. NEW REGRESSION TESTS: T17-T24
    # ======================================

    # The helper returns eight boolean results.
    # extend() adds each result to the existing
    # results list.

    results.extend(
        run_category_regression_tests()
    )


    # ======================================
    # 7. FINAL SUMMARY
    # ======================================

    total = len(results)

    passed = sum(results)

    failed = total - passed

    summary = {
        "total_tests": total,

        "passed_tests": passed,

        "failed_tests": failed,

        "pass_rate": (
            passed / total
            if total
            else 0.0
        )
    }

    print("\n" + "=" * 70)
    print("VALIDATOR TEST SUMMARY")
    print("=" * 70)

    print(
        json.dumps(
            summary,
            indent=4
        )
    )

    if passed != total:

        raise SystemExit(1)


# ==========================================
# 8. ENTRY POINT
# ==========================================

if __name__ == "__main__":
    main()
