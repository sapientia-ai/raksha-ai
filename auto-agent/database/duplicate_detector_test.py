
"""
Unit tests for duplicate detection.

Uses an isolated in-memory SQLite database.
Does not modify the project database.
"""

import sqlite3
import unittest

from copy import deepcopy
from unittest.mock import patch

from database.case_creation_schemas import (
    CaseCreationInput
)

from database.duplicate_detector import (
    AutomotiveDuplicateDetector,
    DuplicateDetectionError
)

from database.text_similarity import (
    normalize_text,
    sequence_similarity,
    jaccard_similarity,
    text_similarity,
    exact_text_match
)


# ==================================================
# 1. Test data
# ==================================================

def valid_case_data():

    return {
        "vehicle": {
            "make": "Synthetic Motors",
            "model": "Prototype A",
            "model_year": 2025,
            "vehicle_category": "M1"
        },

        "system": "ADAS",

        "component": "AEBS",

        "issue_title":
            "Unexpected emergency braking",

        "issue_description":
            "Emergency braking occurs without "
            "a visible obstacle.",

        "operating_conditions":
            "Highway driving during heavy rain",

        "severity": "high"
    }


# ==================================================
# 2. Text similarity tests
# ==================================================

class TestTextSimilarity(unittest.TestCase):

    def test_01_normalization(self):

        self.assertEqual(
            normalize_text(
                "  Unexpected, BRAKING! "
            ),
            "unexpected braking"
        )

    def test_02_synthetic_prefix_removed(self):

        self.assertEqual(
            normalize_text(
                "Synthetic investigation: "
                "Unexpected braking"
            ),
            "unexpected braking"
        )

    def test_03_identical_text(self):

        self.assertAlmostEqual(
            text_similarity(
                "Emergency braking",
                "Emergency braking"
            ),
            1.0
        )

    def test_04_empty_text(self):

        self.assertEqual(
            text_similarity("", ""),
            0.0
        )

    def test_05_jaccard_similarity(self):

        self.assertAlmostEqual(
            jaccard_similarity(
                "unexpected emergency braking",
                "unexpected automatic emergency braking"
            ),
            0.75
        )

    def test_06_exact_normalized_match(self):

        self.assertTrue(
            exact_text_match(
                "Emergency BRAKING!",
                "emergency braking"
            )
        )

    def test_07_empty_exact_match(self):

        self.assertFalse(
            exact_text_match("", "")
        )

    def test_08_sequence_symmetry(self):

        self.assertAlmostEqual(
            sequence_similarity("tide", "diet"),
            sequence_similarity("diet", "tide")
        )

    def test_09_similarity_range(self):

        score = text_similarity(
            "Emergency braking",
            "Battery overheating"
        )

        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)


# ==================================================
# 3. Duplicate detector tests
# ==================================================

class TestDuplicateDetector(unittest.TestCase):

    def setUp(self):

        self.connection = sqlite3.connect(
            ":memory:"
        )

        self.connection.executescript("""
            CREATE TABLE vehicles (
                vehicle_id INTEGER PRIMARY KEY,
                make TEXT,
                model TEXT,
                model_year INTEGER,
                vehicle_category TEXT
            );

            CREATE TABLE vehicle_systems (
                system_id INTEGER PRIMARY KEY,
                system_name TEXT,
                component TEXT
            );

            CREATE TABLE investigation_cases (
                case_id TEXT PRIMARY KEY,
                vehicle_id INTEGER,
                system_id INTEGER,
                issue_title TEXT,
                issue_description TEXT,
                operating_conditions TEXT,
                status TEXT,
                source_type TEXT
            );

            INSERT INTO vehicles VALUES (
                1,
                'Synthetic Motors',
                'Prototype A',
                2025,
                'M1'
            );

            INSERT INTO vehicle_systems VALUES (
                1,
                'ADAS',
                'AEBS'
            );

            INSERT INTO investigation_cases VALUES (
                'INV-001',
                1,
                1,
                'Unexpected emergency braking',
                'Synthetic investigation: Emergency
                braking occurs without a visible obstacle.',
                'Highway driving during heavy rain',
                'open',
                'synthetic'
            );
        """)

        self.detector = (
            AutomotiveDuplicateDetector()
        )

    def tearDown(self):

        self.connection.close()

    def detect(self, data=None):

        if data is None:
            data = valid_case_data()

        case = CaseCreationInput.model_validate(
            data
        )

        return self.detector.detect(
            case,
            connection=self.connection
        )

    def test_10_exact_duplicate(self):

        result = self.detect()

        self.assertTrue(
            result["duplicate_found"]
        )

        self.assertEqual(
            result["status"],
            "duplicate_detected"
        )

        self.assertEqual(
            result["duplicate_cases"][0]["case_id"],
            "INV-001"
        )

        self.assertEqual(
            result["duplicate_cases"][0]["match_type"],
            "exact_title"
        )

    def test_11_case_insensitive_vehicle(self):

        data = valid_case_data()

        data["vehicle"]["make"] = (
            "synthetic motors"
        )

        data["vehicle"]["model"] = (
            "prototype a"
        )

        self.assertTrue(
            self.detect(data)["duplicate_found"]
        )

    def test_12_different_vehicle(self):

        data = valid_case_data()

        data["vehicle"]["model"] = (
            "Prototype B"
        )

        result = self.detect(data)

        self.assertFalse(
            result["duplicate_found"]
        )

        self.assertEqual(
            result["candidate_count"],
            0
        )

    def test_13_different_model_year(self):

        data = valid_case_data()

        data["vehicle"]["model_year"] = 2024

        self.assertFalse(
            self.detect(data)["duplicate_found"]
        )

    def test_14_different_component(self):

        data = valid_case_data()

        data["component"] = "ACC"

        self.assertFalse(
            self.detect(data)["duplicate_found"]
        )

    def test_15_different_vehicle_category(self):

        data = valid_case_data()

        data["vehicle"]["vehicle_category"] = "N1"

        self.assertFalse(
            self.detect(data)["duplicate_found"]
        )

    def test_16_exact_description(self):

        data = valid_case_data()

        data["issue_title"] = (
            "False braking activation"
        )

        result = self.detect(data)

        self.assertTrue(
            result["duplicate_found"]
        )

        self.assertEqual(
            result["duplicate_cases"][0]["match_type"],
            "exact_description"
        )

    def test_17_fuzzy_duplicate(self):

        data = valid_case_data()

        data["issue_title"] = (
            "Unexpected automatic emergency braking"
        )

        data["issue_description"] = (
            "Emergency braking occurs without "
            "any visible obstacle."
        )

        result = self.detect(data)

        self.assertTrue(
            result["duplicate_found"]
        )

        self.assertEqual(
            result["duplicate_cases"][0]["match_type"],
            "similar_text"
        )

    def test_18_unrelated_symptom(self):

        data = valid_case_data()

        data["issue_title"] = (
            "Warning indicator unavailable"
        )

        data["issue_description"] = (
            "Dashboard warning lamp remains off "
            "during diagnostic self test."
        )

        data["operating_conditions"] = (
            "Stationary workshop inspection"
        )

        result = self.detect(data)

        self.assertFalse(
            result["duplicate_found"]
        )

        self.assertEqual(
            result["candidate_count"],
            1
        )

    def test_19_invalid_threshold(self):

        with self.assertRaises(ValueError):

            AutomotiveDuplicateDetector(
                threshold=1.5
            )

    def test_20_invalid_nan_threshold(self):

        with self.assertRaises(ValueError):

            AutomotiveDuplicateDetector(
                threshold=float("nan")
            )

    def test_21_sql_injection_is_parameterized(self):

        data = valid_case_data()

        data["vehicle"]["model"] = (
            "Prototype A' OR 1=1 --"
        )

        result = self.detect(data)

        self.assertEqual(
            result["candidate_count"],
            0
        )

        count = self.connection.execute(
            "SELECT COUNT(*) "
            "FROM investigation_cases"
        ).fetchone()[0]

        self.assertEqual(count, 1)

    def test_22_no_database_write(self):

        before = self.connection.total_changes

        self.detect()

        after = self.connection.total_changes

        self.assertEqual(before, after)

    def test_23_database_failure(self):

        self.connection.execute(
            "DROP TABLE investigation_cases"
        )

        with self.assertRaises(
            DuplicateDetectionError
        ):

            self.detect()

    def test_24_user_reported_title_withheld(self):

        self.connection.execute("""
            UPDATE investigation_cases
            SET source_type = 'user_reported'
        """)

        result = self.detect()

        self.assertEqual(
            result["duplicate_cases"][0]["issue_title"],
            "User-reported investigation"
        )

    def test_25_existing_connection_remains_open(self):

        self.detect()

        result = self.connection.execute(
            "SELECT 1"
        ).fetchone()

        self.assertEqual(
            result[0],
            1
        )

    def test_26_closed_case_still_detected(self):

        self.connection.execute("""
            UPDATE investigation_cases
            SET status = 'closed'
        """)

        self.assertTrue(
            self.detect()["duplicate_found"]
        )

    def test_27_multiple_duplicates(self):

        self.connection.execute("""
            INSERT INTO investigation_cases
            SELECT
                'INV-002',
                vehicle_id,
                system_id,
                issue_title,
                issue_description,
                operating_conditions,
                status,
                source_type
            FROM investigation_cases
            WHERE case_id = 'INV-001'
        """)

        result = self.detect()

        self.assertEqual(
            result["duplicate_count"],
            2
        )

        self.assertEqual(
            result["duplicate_cases"][0]["case_id"],
            "INV-001"
        )

    def test_28_owned_connection_closed(self):

        with patch(
            "database.duplicate_detector.get_connection",
            return_value=self.connection
        ) as mocked_connection:

            case = CaseCreationInput.model_validate(
                valid_case_data()
            )

            self.detector.detect(case)

            mocked_connection.assert_called_once_with(
                read_only=True
            )

        with self.assertRaises(
            sqlite3.ProgrammingError
        ):

            self.connection.execute("SELECT 1")


if __name__ == "__main__":

    unittest.main(verbosity=2)
