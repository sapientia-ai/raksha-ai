
"""
Transactional case write repository tests.

Uses temporary SQLite databases and the actual
project schema.sql.

The project investigation database is not modified.
"""

import sqlite3
import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from database.case_creation_schemas import (
    CaseCreationInput
)

from database.case_write_repository import (
    AutomotiveCaseWriteRepository,
    CaseWriteRepositoryError
)

from database.duplicate_detector import (
    DuplicateDetectionError
)


# ==================================================
# 1. Configuration
# ==================================================

SCHEMA_PATH = (
    Path(__file__).resolve().parent
    / "schema.sql"
)


# ==================================================
# 2. Test input
# ==================================================

def build_case(**overrides):

    data = {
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

        "severity": "high",

        "standard_references": [
            {
                "standard_id": "AIS-185",
                "clause": "",
                "relevance_note":
                    "Candidate AEBS reference."
            }
        ]
    }

    data.update(overrides)

    return CaseCreationInput.model_validate(
        data
    )


def build_different_case(**overrides):

    data = {
        "issue_title":
            "Dashboard warning indicator unavailable",

        "issue_description":
            "Warning lamp remains off during "
            "diagnostic self test.",

        "operating_conditions":
            "Stationary workshop inspection"
    }

    data.update(overrides)

    return build_case(**data)


# ==================================================
# 3. Test class
# ==================================================

class TestCaseWriteRepository(unittest.TestCase):

    def setUp(self):

        self.temp_directory = (
            tempfile.TemporaryDirectory()
        )

        self.addCleanup(
            self.temp_directory.cleanup
        )

        self.database_path = (
            Path(self.temp_directory.name)
            / "test_investigations.db"
        )

        connection = self.connect()

        try:

            connection.executescript(
                SCHEMA_PATH.read_text(
                    encoding="utf-8"
                )
            )

            connection.commit()

        finally:

            connection.close()

        self.repository = (
            AutomotiveCaseWriteRepository(
                connection_factory=self.connect
            )
        )

    # ----------------------------------------------
    # Isolated connection factory
    # ----------------------------------------------

    def connect(self):

        connection = sqlite3.connect(
            self.database_path,
            timeout=10
        )

        connection.row_factory = sqlite3.Row

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        return connection

    # ----------------------------------------------
    # Read helper
    # ----------------------------------------------

    def query(self, sql, parameters=()):

        connection = self.connect()

        try:

            return connection.execute(
                sql,
                parameters
            ).fetchall()

        finally:

            connection.close()

    # ----------------------------------------------
    # Table count helper
    # ----------------------------------------------

    def counts(self):

        tables = (
            "vehicles",
            "vehicle_systems",
            "investigation_cases",
            "case_standard_references"
        )

        return {
            table: self.query(
                f"SELECT COUNT(*) FROM {table}"
            )[0][0]

            for table in tables
        }

    # ----------------------------------------------
    # Create helper
    # ----------------------------------------------

    def create(self, case=None):

        if case is None:

            case = build_case()

        return self.repository.create_case(
            case
        )

    # ----------------------------------------------
    # WR-01
    # ----------------------------------------------

    def test_01_create_valid_case(self):

        result = self.create()

        self.assertEqual(
            result["response"]["status"],
            "created",
            result
        )

        self.assertEqual(
            result["transaction_status"],
            "committed"
        )

        self.assertTrue(
            result["response"]["case_created"]
        )

    # ----------------------------------------------
    # WR-02
    # ----------------------------------------------

    def test_02_first_case_id(self):

        result = self.create()

        self.assertEqual(
            result["response"]["case_id"],
            "INV-001"
        )

    # ----------------------------------------------
    # WR-03
    # ----------------------------------------------

    def test_03_sequential_case_ids(self):

        first = self.create()

        second = self.create(
            build_different_case()
        )

        self.assertEqual(
            first["response"]["case_id"],
            "INV-001"
        )

        self.assertEqual(
            second["response"]["case_id"],
            "INV-002"
        )

    # ----------------------------------------------
    # WR-04
    # ----------------------------------------------

    def test_04_reuse_vehicle(self):

        self.create()

        result = self.create(
            build_different_case()
        )

        self.assertEqual(
            result["response"]["status"],
            "created"
        )

        self.assertFalse(
            result["metadata"]["vehicle_created"]
        )

        self.assertEqual(
            self.counts()["vehicles"],
            1
        )

    # ----------------------------------------------
    # WR-05
    # ----------------------------------------------

    def test_05_reuse_system(self):

        self.create()

        result = self.create(
            build_different_case()
        )

        self.assertEqual(
            result["response"]["status"],
            "created"
        )

        self.assertFalse(
            result["metadata"]["system_created"]
        )

        self.assertEqual(
            self.counts()["vehicle_systems"],
            1
        )

    # ----------------------------------------------
    # WR-06
    # ----------------------------------------------

    def test_06_new_vehicle(self):

        self.create()

        result = self.create(
            build_case(
                vehicle={
                    "make": "Synthetic Motors",
                    "model": "Prototype Z",
                    "model_year": 2025,
                    "vehicle_category": "M1"
                }
            )
        )

        self.assertEqual(
            result["response"]["status"],
            "created"
        )

        self.assertTrue(
            result["metadata"]["vehicle_created"]
        )

        self.assertEqual(
            self.counts()["vehicles"],
            2
        )

    # ----------------------------------------------
    # WR-07
    # ----------------------------------------------

    def test_07_new_component(self):

        self.create()

        result = self.create(
            build_different_case(
                component="Warning Display"
            )
        )

        self.assertEqual(
            result["response"]["status"],
            "created"
        )

        self.assertTrue(
            result["metadata"]["system_created"]
        )

        self.assertEqual(
            self.counts()["vehicle_systems"],
            2
        )

    # ----------------------------------------------
    # WR-08
    # ----------------------------------------------

    def test_08_candidate_standard_reference(self):

        self.create()

        rows = self.query("""
            SELECT
                standard_id,
                verification_status
            FROM case_standard_references
        """)

        self.assertEqual(len(rows), 1)

        self.assertEqual(
            rows[0]["standard_id"],
            "AIS-185"
        )

        self.assertEqual(
            rows[0]["verification_status"],
            "candidate"
        )

    # ----------------------------------------------
    # WR-09
    # ----------------------------------------------

    def test_09_no_standard_references(self):

        result = self.create(
            build_case(
                standard_references=[]
            )
        )

        self.assertEqual(
            result["response"]["status"],
            "created"
        )

        self.assertEqual(
            self.counts()[
                "case_standard_references"
            ],
            0
        )

    # ----------------------------------------------
    # WR-10
    # ----------------------------------------------

    def test_10_duplicate_rejected(self):

        first = self.create()

        self.assertEqual(
            first["response"]["status"],
            "created"
        )

        before = self.counts()

        result = self.create()

        self.assertEqual(
            result["response"]["status"],
            "duplicate_detected"
        )

        self.assertFalse(
            result["response"]["case_created"]
        )

        self.assertEqual(
            result["transaction_status"],
            "rolled_back"
        )

        self.assertEqual(
            before,
            self.counts()
        )

    # ----------------------------------------------
    # WR-11
    # ----------------------------------------------

    def test_11_duplicate_check_failure(self):

        before = self.counts()

        with patch.object(
            self.repository.duplicate_detector,
            "detect",
            side_effect=DuplicateDetectionError(
                "Simulated failure"
            )
        ):

            result = self.create()

        self.assertEqual(
            result["response"]["error_code"],
            "DUPLICATE_CHECK_FAILED"
        )

        self.assertEqual(
            result["transaction_status"],
            "rolled_back"
        )

        self.assertEqual(
            before,
            self.counts()
        )

    # ----------------------------------------------
    # WR-12
    # ----------------------------------------------

    def test_12_reference_failure_rolls_back(self):

        before = self.counts()

        # Fail after vehicle, system and case
        # have already been inserted.

        with patch.object(
            self.repository,
            "_insert_standard_references",
            side_effect=sqlite3.IntegrityError(
                "Simulated reference failure"
            )
        ):

            result = self.create()

        self.assertEqual(
            result["response"]["status"],
            "error"
        )

        self.assertEqual(
            result["transaction_status"],
            "rolled_back"
        )

        self.assertEqual(
            before,
            self.counts()
        )

    # ----------------------------------------------
    # WR-13
    # ----------------------------------------------

    def test_13_verification_failure_rolls_back(self):

        before = self.counts()

        with patch.object(
            self.repository,
            "_verify_insert",
            side_effect=CaseWriteRepositoryError(
                "Simulated verification failure"
            )
        ):

            result = self.create()

        self.assertEqual(
            result["response"]["status"],
            "error"
        )

        self.assertEqual(
            result["transaction_status"],
            "rolled_back"
        )

        self.assertEqual(
            before,
            self.counts()
        )

    # ----------------------------------------------
    # WR-14
    # ----------------------------------------------

    def test_14_initial_root_cause(self):

        self.create()

        row = self.query("""
            SELECT
                root_cause,
                root_cause_status,
                corrective_action,
                status
            FROM investigation_cases
        """)[0]

        self.assertIsNone(
            row["root_cause"]
        )

        self.assertEqual(
            row["root_cause_status"],
            "unknown"
        )

        self.assertIsNone(
            row["corrective_action"]
        )

        self.assertEqual(
            row["status"],
            "open"
        )

    # ----------------------------------------------
    # WR-15
    # ----------------------------------------------

    def test_15_user_reported_provenance(self):

        self.create()

        row = self.query("""
            SELECT source_type
            FROM investigation_cases
        """)[0]

        self.assertEqual(
            row["source_type"],
            "user_reported"
        )

    # ----------------------------------------------
    # WR-16
    # ----------------------------------------------

    def test_16_foreign_key_integrity(self):

        self.create()

        violations = self.query(
            "PRAGMA foreign_key_check"
        )

        self.assertEqual(
            violations,
            []
        )

    # ----------------------------------------------
    # WR-17
    # ----------------------------------------------

    def test_17_parameterized_insert(self):

        title = (
            "Unexpected braking'; "
            "DROP TABLE vehicles; --"
        )

        result = self.create(
            build_case(
                issue_title=title
            )
        )

        self.assertEqual(
            result["response"]["status"],
            "created"
        )

        row = self.query("""
            SELECT issue_title
            FROM investigation_cases
        """)[0]

        self.assertEqual(
            row["issue_title"],
            title
        )

        self.assertEqual(
            self.counts()["vehicles"],
            1
        )

    # ----------------------------------------------
    # WR-18
    # ----------------------------------------------

    def test_18_concurrent_duplicate_writes(self):

        def worker():

            return self.create(
                build_case()
            )

        with ThreadPoolExecutor(
            max_workers=2
        ) as executor:

            futures = [
                executor.submit(worker)
                for _ in range(2)
            ]

            results = [
                future.result(timeout=20)
                for future in futures
            ]

        statuses = sorted(
            result["response"]["status"]
            for result in results
        )

        self.assertEqual(
            statuses,
            [
                "created",
                "duplicate_detected"
            ]
        )

        self.assertEqual(
            self.counts()["investigation_cases"],
            1
        )

    # ----------------------------------------------
    # WR-19
    # ----------------------------------------------

    def test_19_numeric_id_beyond_999(self):

        self.create(
            build_case(
                standard_references=[]
            )
        )

        connection = self.connect()

        try:

            connection.execute("""
                UPDATE investigation_cases
                SET case_id = 'INV-999'
                WHERE case_id = 'INV-001'
            """)

            connection.commit()

        finally:

            connection.close()

        second = self.create(
            build_different_case()
        )

        self.assertEqual(
            second["response"]["case_id"],
            "INV-1000"
        )

        third = self.create(
            build_case(
                component="Front Camera"
            )
        )

        self.assertEqual(
            third["response"]["case_id"],
            "INV-1001"
        )

    # ----------------------------------------------
    # WR-20
    # ----------------------------------------------

    def test_20_database_unavailable(self):

        def failing_connection():

            raise sqlite3.OperationalError(
                "Simulated database unavailable"
            )

        repository = (
            AutomotiveCaseWriteRepository(
                connection_factory=failing_connection
            )
        )

        result = repository.create_case(
            build_case()
        )

        self.assertEqual(
            result["response"]["status"],
            "error"
        )

        self.assertEqual(
            result["response"]["error_code"],
            "DATABASE_OPERATION_ERROR"
        )

        self.assertFalse(
            result["response"]["case_created"]
        )

        self.assertEqual(
            result["transaction_status"],
            "not_started"
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
