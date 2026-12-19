
"""Unit tests for validation diagnostics."""

import unittest

from tools.validation_diagnostics import (
    classify_schema_error,
    inspect_tool_arguments,
    build_validation_diagnostics,
    summarize_diagnostics
)


class ValidationDiagnosticsTests(unittest.TestCase):

    def valid_knowledge_call(self):

        return {
            "name": "automotive_knowledge_search",
            "args": {
                "question": "Explain AIS-150."
            },
            "id": "test-001"
        }

    def valid_local_call(self):

        return {
            "name": "vehicle_issue_lookup",
            "args": {
                "source": "local",
                "local_query": {
                    "case_id": "INV-001"
                }
            },
            "id": "test-002"
        }

    def valid_public_call(self):

        return {
            "name": "vehicle_issue_lookup",
            "args": {
                "source": "public",
                "public_query": {
                    "make": "Nissan",
                    "model": "Rogue",
                    "model_year": 2019,
                    "component": "AEBS"
                }
            },
            "id": "test-003"
        }

    # ==============================================
    # Schema tests
    # ==============================================

    def test_01_valid_knowledge(self):

        report = inspect_tool_arguments(
            self.valid_knowledge_call()
        )

        self.assertTrue(
            report["schema_validation_passed"]
        )

    def test_02_valid_local(self):

        report = inspect_tool_arguments(
            self.valid_local_call()
        )

        self.assertTrue(
            report["schema_validation_passed"]
        )

    def test_03_valid_public(self):

        report = inspect_tool_arguments(
            self.valid_public_call()
        )

        self.assertTrue(
            report["schema_validation_passed"]
        )

    def test_04_unknown_tool(self):

        report = inspect_tool_arguments({
            "name": "unknown_tool",
            "args": {}
        })

        self.assertFalse(report["tool_registered"])

    def test_05_missing_model_year(self):

        call = self.valid_public_call()

        del call["args"]["public_query"]["model_year"]

        report = inspect_tool_arguments(call)

        self.assertFalse(
            report["schema_validation_passed"]
        )

        self.assertTrue(
            any(
                error["category"] ==
                "missing_required_field"
                for error in report["schema_errors"]
            )
        )

    def test_06_unexpected_field(self):

        call = self.valid_public_call()

        call["args"]["public_query"]["issue"] = "AEBS"

        report = inspect_tool_arguments(call)

        self.assertTrue(
            any(
                error["category"] == "unexpected_field"
                for error in report["schema_errors"]
            )
        )

    def test_07_invalid_severity(self):

        call = self.valid_local_call()

        call["args"]["local_query"]["severity"] = (
            "urgent"
        )

        report = inspect_tool_arguments(call)

        self.assertFalse(
            report["schema_validation_passed"]
        )

    def test_08_invalid_year_type(self):

        call = self.valid_public_call()

        call["args"]["public_query"]["model_year"] = (
            "2019"
        )

        report = inspect_tool_arguments(call)

        self.assertFalse(
            report["schema_validation_passed"]
        )

    def test_09_invalid_source(self):

        call = self.valid_local_call()

        call["args"]["source"] = "internet"

        report = inspect_tool_arguments(call)

        self.assertFalse(
            report["schema_validation_passed"]
        )

    def test_10_invalid_arguments(self):

        call = self.valid_local_call()

        call["args"] = "invalid"

        report = inspect_tool_arguments(call)

        self.assertFalse(
            report["schema_validation_passed"]
        )

    # ==============================================
    # Intent diagnostics tests
    # ==============================================

    def test_11_intent_rejection(self):

        execution = {
            "execution_status": "rejected",
            "intent_validation": {
                "allowed": False,
                "detected_intent": "issue_lookup",
                "issues": [
                    "Ungrounded public filter: model"
                ]
            },
            "result": {
                "error_code": "TOOL_INTENT_REJECTED"
            }
        }

        report = build_validation_diagnostics(
            self.valid_public_call(),
            execution
        )

        self.assertFalse(
            report["intent_validation_passed"]
        )

        self.assertEqual(
            report["failure_stage"],
            "intent"
        )

        self.assertEqual(
            report["intent_issue_count"],
            1
        )

    def test_12_successful_execution(self):

        execution = {
            "execution_status": "success",
            "intent_validation": {
                "allowed": True,
                "detected_intent": "issue_lookup",
                "issues": []
            },
            "result": {
                "status": "success"
            }
        }

        report = build_validation_diagnostics(
            self.valid_local_call(),
            execution
        )

        self.assertTrue(
            report["intent_validation_passed"]
        )

        self.assertIsNone(
            report["failure_stage"]
        )

    def test_13_schema_only(self):

        report = build_validation_diagnostics(
            self.valid_local_call()
        )

        self.assertFalse(
            report["intent_validation_performed"]
        )

        self.assertIsNone(
            report["intent_validation_passed"]
        )

    def test_14_backend_failure(self):

        execution = {
            "execution_status": "error",
            "intent_validation": {
                "allowed": True,
                "issues": []
            },
            "result": {
                "error_code": "BACKEND_ERROR"
            }
        }

        report = build_validation_diagnostics(
            self.valid_local_call(),
            execution
        )

        self.assertEqual(
            report["failure_stage"],
            "execution"
        )

    # ==============================================
    # Aggregation tests
    # ==============================================

    def test_15_summary(self):

        reports = [
            build_validation_diagnostics(
                self.valid_local_call()
            ),
            build_validation_diagnostics({
                "name": "unknown_tool",
                "args": {}
            })
        ]

        summary = summarize_diagnostics(reports)

        self.assertEqual(
            summary["total_tool_calls"], 2
        )

        self.assertEqual(
            summary["schema_passed"], 1
        )

        self.assertEqual(
            summary["schema_failed"], 1
        )

    def test_16_error_classification(self):

        self.assertEqual(
            classify_schema_error("missing"),
            "missing_required_field"
        )

        self.assertEqual(
            classify_schema_error("extra_forbidden"),
            "unexpected_field"
        )

    def test_17_no_raw_input_in_errors(self):

        call = self.valid_public_call()

        call["args"]["public_query"]["model_year"] = (
            "SENSITIVE_TEST_VALUE"
        )

        report = inspect_tool_arguments(call)

        self.assertNotIn(
            "SENSITIVE_TEST_VALUE",
            str(report)
        )

    def test_18_empty_summary(self):

        summary = summarize_diagnostics([])

        self.assertEqual(
            summary["total_tool_calls"], 0
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
