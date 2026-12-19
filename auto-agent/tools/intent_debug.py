
"""
Debug vehicle issue lookup intent validation.

Purpose:
Identify why valid vehicle lookup arguments
are rejected during MCP execution.

No LLM or public API calls are required.
"""

import json

from tools.tool_intent_guard import (
    AutomotiveToolIntentGuard,
    detect_intent
)

from tools.issue_intent_guard import (
    validate_issue_arguments
)

from tools.tool_executor import (
    AutomotiveToolExecutor
)


def print_json(data):

    print(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
            default=str
        )
    )


def main():

    question = "Find local investigation INV-001."

    arguments = {
        "source": "local",
        "local_query": {
            "case_id": "INV-001"
        }
    }

    tool_call = {
        "name": "vehicle_issue_lookup",
        "args": arguments,
        "id": "debug-001",
        "type": "tool_call"
    }

    print("=" * 65)
    print("VEHICLE ISSUE INTENT DEBUG")
    print("=" * 65)

    print("\nOriginal question:")
    print(question)

    print("\nGenerated arguments:")
    print_json(arguments)

    # ==============================================
    # Test 1: Intent classification
    # ==============================================

    print("\n1. INTENT CLASSIFICATION")

    detected_intent = detect_intent(question)

    print("Detected intent:", detected_intent)

    print(
        "Result:",
        "PASS"
        if detected_intent == "issue_lookup"
        else "FAIL"
    )

    # ==============================================
    # Test 2: Issue-specific argument validation
    # ==============================================

    print("\n2. ISSUE ARGUMENT VALIDATION")

    issues = validate_issue_arguments(
        question,
        arguments
    )

    print_json(issues)

    print(
        "Result:",
        "PASS" if not issues else "FAIL"
    )

    # ==============================================
    # Test 3: Main intent guard
    # ==============================================

    print("\n3. MAIN INTENT GUARD")

    guard = AutomotiveToolIntentGuard()

    guard_result = guard.validate(
        question,
        tool_call
    )

    print_json(guard_result)

    print(
        "Result:",
        "PASS"
        if guard_result.get("allowed")
        else "FAIL"
    )

    # ==============================================
    # Test 4: Actual tool executor
    # ==============================================

    print("\n4. TOOL EXECUTOR")

    executor = AutomotiveToolExecutor()

    execution = executor.execute(
        tool_call,
        original_question=question
    )

    print_json({
        "execution_status": execution.get(
            "execution_status"
        ),
        "intent_validation": execution.get(
            "intent_validation"
        ),
        "execution_ms": execution.get(
            "execution_ms"
        ),
        "result": execution.get("result")
    })

    # ==============================================
    # Final summary
    # ==============================================

    print("\n" + "=" * 65)
    print("DEBUG SUMMARY")
    print("=" * 65)

    print(
        "Intent classification:",
        detected_intent == "issue_lookup"
    )

    print(
        "Argument validation:",
        not issues
    )

    print(
        "Main intent guard:",
        guard_result.get("allowed")
    )

    print(
        "Executor status:",
        execution.get("execution_status")
    )


if __name__ == "__main__":

    main()
