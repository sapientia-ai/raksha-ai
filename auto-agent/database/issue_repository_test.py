
"""
Unit tests for the automotive issue repository.

Phase 3.2 - Step 4.1
"""

import tempfile
import unittest
import sqlite3

from pathlib import Path

from pydantic import ValidationError

from database.db_config import database_session

from database.initialize_db import initialize_database

from database.generate_dataset import generate_dataset

from database.seed_data import seed_database

from database.issue_repository import (
    AutomotiveIssueRepository
)

from database.repository_schemas import (
    IssueSearchInput,
    IssueSearchResponse
)


class TestIssueRepository(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.temp_dir = tempfile.TemporaryDirectory()

        cls.addClassCleanup(cls.temp_dir.cleanup)

        cls.db_path = (
            Path(cls.temp_dir.name) / "test.db"
        )

        initialize_database(cls.db_path)

        cls.dataset = generate_dataset()

        seed_database(
            cls.dataset,
            cls.db_path
        )

        cls.repository = AutomotiveIssueRepository(
            cls.db_path
        )

    def get_ids(self, response):

        return {
            case["case_id"]
            for case in response["results"]
        }

    # ======================================
    # BASIC RETRIEVAL
    # ======================================

    def test_01_total_case_count(self):

        self.assertEqual(
            self.repository.count_cases(),
            50
        )

    def test_02_exact_case_lookup(self):

        case = self.repository.get_case("INV-001")

        self.assertIsNotNone(case)

        self.assertEqual(
            case["case_id"],
            "INV-001"
        )

        self.assertEqual(
            case["issue_title"],
            "Unexpected emergency braking"
        )

    def test_03_unknown_case(self):

        case = self.repository.get_case("INV-999")

        self.assertIsNone(case)

    def test_04_system_filter(self):

        response = self.repository.search({
            "system": "ADAS",
            "limit": 50
        })

        expected_ids = {
            f"INV-{index:03d}"
            for index in range(1, 16)
        }

        self.assertEqual(
            response["total_matches"],
            15
        )

        self.assertEqual(
            self.get_ids(response),
            expected_ids
        )

    def test_05_component_filter(self):

        response = self.repository.search({
            "component": "AEBS"
        })

        self.assertEqual(
            self.get_ids(response),
            {"INV-001", "INV-002"}
        )

    # ======================================
    # COMBINED FILTERS
    # ======================================

    def test_06_system_severity_filter(self):

        response = self.repository.search({
            "system": "Braking",
            "severity": "critical"
        })

        self.assertEqual(
            self.get_ids(response),
            {"INV-018", "INV-024"}
        )

    def test_07_unresolved_filter(self):

        response = self.repository.search({
            "unresolved_only": True,
            "limit": 50
        })

        self.assertEqual(
            response["total_matches"],
            30
        )

        for case in response["results"]:

            self.assertIn(
                case["status"],
                {"open", "investigating"}
            )

    def test_08_unresolved_component(self):

        response = self.repository.search({
            "component": "AEBS",
            "unresolved_only": True
        })

        self.assertEqual(
            self.get_ids(response),
            {"INV-001", "INV-002"}
        )

    def test_09_standard_filter(self):

        response = self.repository.search({
            "standard_id": "AIS-150",
            "limit": 50
        })

        expected_ids = {
            f"INV-{index:03d}"
            for index in range(16, 26)
        }

        self.assertEqual(
            self.get_ids(response),
            expected_ids
        )

    def test_10_vehicle_filter(self):

        response = self.repository.search({
            "model": "Prototype B",
            "limit": 50
        })

        expected_ids = {
            case.case_id
            for case in self.dataset.cases
            if case.vehicle.model == "Prototype B"
        }

        self.assertGreater(
            len(expected_ids),
            0
        )

        self.assertEqual(
            self.get_ids(response),
            expected_ids
        )

    # ======================================
    # KEYWORD RETRIEVAL
    # ======================================

    def test_11_keyword_search(self):

        response = self.repository.search({
            "keyword": "emergency braking",
            "limit": 50
        })

        self.assertIn(
            "INV-001",
            self.get_ids(response)
        )

    def test_12_case_insensitive_search(self):

        lower = self.repository.search({
            "keyword": "emergency braking"
        })

        upper = self.repository.search({
            "keyword": "EMERGENCY BRAKING"
        })

        self.assertEqual(
            self.get_ids(lower),
            self.get_ids(upper)
        )

    def test_13_unknown_keyword(self):

        response = self.repository.search({
            "keyword": "chocolate cake"
        })

        self.assertEqual(
            response["status"],
            "no_results"
        )

        self.assertEqual(
            response["total_matches"],
            0
        )

        self.assertEqual(
            response["results"],
            []
        )

    # ======================================
    # PAGINATION AND SORTING
    # ======================================

    def test_14_pagination(self):

        first = self.repository.search({
            "limit": 10,
            "offset": 0,
            "sort_by": "case_id"
        })

        second = self.repository.search({
            "limit": 10,
            "offset": 10,
            "sort_by": "case_id"
        })

        self.assertEqual(
            first["total_matches"],
            50
        )

        self.assertEqual(
            first["result_count"],
            10
        )

        self.assertEqual(
            second["result_count"],
            10
        )

        self.assertFalse(
            self.get_ids(first)
            & self.get_ids(second)
        )

        self.assertTrue(first["has_more"])

    def test_15_last_page(self):

        response = self.repository.search({
            "limit": 10,
            "offset": 45,
            "sort_by": "case_id"
        })

        self.assertEqual(
            response["result_count"],
            5
        )

        self.assertFalse(
            response["has_more"]
        )

    def test_16_offset_beyond_results(self):

        response = self.repository.search({
            "limit": 10,
            "offset": 100
        })

        self.assertEqual(
            response["total_matches"],
            50
        )

        self.assertEqual(
            response["result_count"],
            0
        )

        self.assertFalse(
            response["has_more"]
        )

    def test_17_severity_sorting(self):

        response = self.repository.search({
            "limit": 50,
            "sort_by": "severity"
        })

        severity_order = {
            "critical": 1,
            "high": 2,
            "medium": 3,
            "low": 4
        }

        ranks = [
            severity_order[case["severity"]]
            for case in response["results"]
        ]

        self.assertEqual(
            ranks,
            sorted(ranks)
        )

    # ======================================
    # SECURITY AND INPUT VALIDATION
    # ======================================

    def test_18_sql_injection_resistance(self):

        payloads = [
            "' OR 1=1 --",
            "'; DROP TABLE vehicles; --",
            "' UNION SELECT * FROM vehicles --"
        ]

        for payload in payloads:

            with self.subTest(payload=payload):

                response = self.repository.search({
                    "keyword": payload
                })

                self.assertEqual(
                    response["total_matches"],
                    0
                )

        self.assertEqual(
            self.repository.count_cases(),
            50
        )

    def test_19_wildcard_escaping(self):

        for keyword in ["%", "_"]:

            with self.subTest(keyword=keyword):

                response = self.repository.search({
                    "keyword": keyword
                })

                self.assertEqual(
                    response["total_matches"],
                    0
                )

    def test_20_invalid_arguments(self):

        invalid_requests = [
            {"limit": 0},
            {"limit": 51},
            {"offset": -1},
            {"severity": "invalid"},
            {"system": "unknown"},
            {"model_year": "2025"},
            {"keyword": "   "},
            {"keyword": "test\x00query"},
            {"unknown_field": "value"},
            {"sort_by": "DROP TABLE vehicles"}
        ]

        for request in invalid_requests:

            with self.subTest(request=request):

                with self.assertRaises(ValidationError):

                    self.repository.search(request)

    def test_21_read_only_connection(self):

        with database_session(
            self.db_path,
            read_only=True
        ) as connection:

            with self.assertRaises(
                sqlite3.OperationalError
            ):

                connection.execute(
                    "DELETE FROM investigation_cases"
                )

        self.assertEqual(
            self.repository.count_cases(),
            50
        )

    # ======================================
    # OUTPUT AND GOVERNANCE
    # ======================================

    def test_22_standard_reference_integrity(self):

        case = self.repository.get_case("INV-001")

        references = case["standard_references"]

        self.assertEqual(
            len(references),
            1
        )

        self.assertEqual(
            references[0]["standard_id"],
            "AIS-185"
        )

        self.assertEqual(
            references[0]["verification_status"],
            "candidate"
        )

    def test_23_provenance_preservation(self):

        response = self.repository.search({
            "limit": 50
        })

        for case in response["results"]:

            self.assertEqual(
                case["source_type"],
                "synthetic"
            )

        self.assertIn(
            "fictional",
            response["disclaimer"]
        )

    def test_24_response_schema_validation(self):

        response = self.repository.search({
            "limit": 5
        })

        validated = (
            IssueSearchResponse.model_validate(
                response
            )
        )

        self.assertEqual(
            validated.result_count,
            5
        )

        self.assertEqual(
            len(validated.results),
            5
        )

    def test_25_filtered_count_consistency(self):

        request = IssueSearchInput(
            system="Braking",
            severity="critical",
            limit=1
        )

        response = self.repository.search(
            request
        )

        count = self.repository.count_cases(
            request
        )

        self.assertEqual(count, 2)

        self.assertEqual(
            response["total_matches"],
            count
        )

        self.assertEqual(
            response["result_count"],
            1
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
