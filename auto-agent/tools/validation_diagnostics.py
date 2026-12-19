
"""
Detailed validation diagnostics for automotive tools.

Captures:
- Tool registration errors
- Pydantic schema errors
- Intent validation errors
- Execution errors

Does not execute tools or modify arguments.
"""

from pydantic import ValidationError

from tools.tool_registry import get_tool


DIAGNOSTICS_VERSION = "1.0.0"


# ==================================================
# 1. Error classification
# ==================================================

def classify_schema_error(error_type):
    """Classify Pydantic errors."""

    if error_type == "missing":
        return "missing_required_field"

    if error_type == "extra_forbidden":
        return "unexpected_field"

    if error_type in {
        "enum",
        "literal_error"
    }:
        return "invalid_allowed_value"

    if error_type in {
        "int_type",
        "int_parsing",
        "string_type",
        "bool_type",
        "bool_parsing",
        "dict_type",
        "model_type",
        "list_type",
        "float_type",
        "float_parsing"
    }:
        return "invalid_data_type"

    if error_type in {
        "greater_than",
        "greater_than_equal",
        "less_than",
        "less_than_equal",
        "string_too_short",
        "string_too_long",
        "string_pattern_mismatch",
        "too_short",
        "too_long"
    }:
        return "constraint_violation"

    if error_type == "value_error":
        return "business_rule_violation"

    return "other_schema_error"


# ==================================================
# 2. Schema diagnostics
# ==================================================

def inspect_tool_arguments(tool_call):
    """
    Validate generated arguments without executing
    the registered tool.
    """

    report = {
        "diagnostics_version": DIAGNOSTICS_VERSION,
        "tool_name": None,
        "tool_registered": False,
        "schema_validation_passed": False,
        "schema_error_count": 0,
        "schema_errors": []
    }

    if not isinstance(tool_call, dict):

        report["schema_errors"].append({
            "field": "tool_call",
            "error_type": "invalid_tool_call",
            "category": "invalid_data_type",
            "message": "Tool call must be a dictionary."
        })

        report["schema_error_count"] = 1

        return report

    tool_name = tool_call.get("name")
    arguments = tool_call.get("args")

    report["tool_name"] = (
        tool_name
        if isinstance(tool_name, str)
        else None
    )

    registered_tool = (
        get_tool(tool_name)
        if isinstance(tool_name, str)
        else None
    )

    if registered_tool is None:

        report["schema_errors"].append({
            "field": "tool_name",
            "error_type": "tool_not_registered",
            "category": "unauthorized_tool",
            "message": "Tool is not registered."
        })

        report["schema_error_count"] = 1

        return report

    report["tool_registered"] = True

    if not isinstance(arguments, dict):

        report["schema_errors"].append({
            "field": "args",
            "error_type": "dict_type",
            "category": "invalid_data_type",
            "message": "Arguments must be a dictionary."
        })

        report["schema_error_count"] = 1

        return report

    schema = registered_tool.args_schema

    if schema is None:

        report["schema_errors"].append({
            "field": "args_schema",
            "error_type": "schema_unavailable",
            "category": "configuration_error",
            "message": "Tool schema is unavailable."
        })

        report["schema_error_count"] = 1

        return report

    try:

        schema.model_validate(arguments)

        report["schema_validation_passed"] = True

    except ValidationError as exc:

        for error in exc.errors(
            include_url=False,
            include_context=False,
            include_input=False
        ):

            field = ".".join(
                str(part)
                for part in error.get("loc", ())
            )

            error_type = error.get(
                "type",
                "unknown"
            )

            category = classify_schema_error(
                error_type
            )

            # Avoid logging raw input values or
            # arbitrary custom exception messages.
            report["schema_errors"].append({
                "field": field or "__root__",
                "error_type": error_type,
                "category": category,
                "message": category.replace("_", " ")
            })

    except Exception:

        report["schema_errors"].append({
            "field": "__root__",
            "error_type": "diagnostics_failure",
            "category": "internal_error",
            "message": "Schema inspection failed."
        })

    report["schema_error_count"] = len(
        report["schema_errors"]
    )

    return report


# ==================================================
# 3. Combined diagnostics
# ==================================================

def build_validation_diagnostics(
    tool_call,
    execution_result=None
):
    """
    Combine independent schema diagnostics with
    actual executor validation results.

    Does not execute or retry a tool.
    """

    report = inspect_tool_arguments(tool_call)

    report.update({
        "intent_validation_performed": False,
        "intent_validation_passed": None,
        "detected_intent": None,
        "intent_issues": [],
        "intent_issue_count": 0,
        "execution_status": "not_executed",
        "execution_error_code": None,
        "failure_stage": None
    })

    if not isinstance(execution_result, dict):

        if not report["schema_validation_passed"]:
            report["failure_stage"] = "schema"

        return report

    # Actual intent guard report from executor

    intent_report = execution_result.get(
        "intent_validation"
    )

    if isinstance(intent_report, dict):

        report["intent_validation_performed"] = True

        report["intent_validation_passed"] = (
            intent_report.get("allowed")
        )

        report["detected_intent"] = (
            intent_report.get("detected_intent")
        )

        issues = intent_report.get("issues", [])

        if isinstance(issues, list):

            report["intent_issues"] = [
                issue
                for issue in issues
                if isinstance(issue, str)
            ]

        report["intent_issue_count"] = len(
            report["intent_issues"]
        )

    # Execution information

    report["execution_status"] = (
        execution_result.get(
            "execution_status",
            "unknown"
        )
    )

    result = execution_result.get("result")

    if isinstance(result, dict):

        report["execution_error_code"] = (
            result.get("error_code")
        )

    # Diagnostic failure classification

    if not report["tool_registered"]:

        report["failure_stage"] = "registration"

    elif not report["schema_validation_passed"]:

        report["failure_stage"] = "schema"

    elif report["intent_validation_passed"] is False:

        report["failure_stage"] = "intent"

    elif report["execution_error_code"]:

        report["failure_stage"] = "execution"

    elif report["execution_status"] in {
        "error",
        "failed",
        "rejected"
    }:

        report["failure_stage"] = "execution"

    return report


# ==================================================
# 4. Aggregate diagnostics
# ==================================================

def summarize_diagnostics(reports):
    """Aggregate validation failures."""

    summary = {
        "total_tool_calls": len(reports),
        "schema_passed": 0,
        "schema_failed": 0,
        "intent_passed": 0,
        "intent_failed": 0,
        "intent_not_performed": 0,
        "schema_error_categories": {},
        "failure_stages": {},
        "execution_error_codes": {}
    }

    for report in reports:

        if report["schema_validation_passed"]:
            summary["schema_passed"] += 1
        else:
            summary["schema_failed"] += 1

        intent_passed = report[
            "intent_validation_passed"
        ]

        if intent_passed is True:
            summary["intent_passed"] += 1

        elif intent_passed is False:
            summary["intent_failed"] += 1

        else:
            summary["intent_not_performed"] += 1

        for error in report["schema_errors"]:

            category = error["category"]

            counts = summary[
                "schema_error_categories"
            ]

            counts[category] = (
                counts.get(category, 0) + 1
            )

        stage = report.get("failure_stage")

        if stage:

            counts = summary["failure_stages"]

            counts[stage] = (
                counts.get(stage, 0) + 1
            )

        code = report.get("execution_error_code")

        if code:

            counts = summary[
                "execution_error_codes"
            ]

            counts[code] = (
                counts.get(code, 0) + 1
            )

    return summary
