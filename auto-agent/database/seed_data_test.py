
"""
Unit tests for transactional database seeding.

Phase 3.2 - Step 2.2

All tests use temporary databases.
The actual project database is not modified.
"""

import hashlib
import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from database.db_config import database_session

from database.initialize_db import (
    initialize_database,
    inspect_database
)

from database.generate_dataset import (
    generate_dataset,
    serialize_dataset,
    build_quality_report,
    EXPECTED_DISTRIBUTION,
    EXPECTED_STATUS_DISTRIBUTION
)

from database.seed_data import (
    load_dataset,
    seed_database,
    SeedConflictError,
    insert_or_verify_case
)


class TestDatabaseSeeding(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.dataset = generate_dataset()

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()

        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)

        self.db_path = self.root / "test.db"

        self.dataset_path = (
            self.root / "vehicle_issues.json"
        )

        self.report_path = (
            self.root / "dataset_report.json"
        )

        initialize_database(self.db_path)

        self.dataset_bytes = serialize_dataset(
            self.dataset
        )

        self.dataset_hash = hashlib.sha256(
            self.dataset_bytes
        ).hexdigest()

        self.dataset_path.write_bytes(
            self.dataset_bytes
        )

        report = build_quality_report(
            self.dataset,
            self.dataset_hash
        )

        self.report_path.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8"
        )

    def get_count(self, table):

        allowed_tables = {
            "vehicles",
            "vehicle_systems",
            "investigation_cases",
            "case_standard_references"
        }

        if table not in allowed_tables:
            raise ValueError("Invalid table")

        with database_session(
            self.db_path,
            read_only=True
        ) as connection:

            return connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

    # ======================================
    # T01 - VALID DATASET LOADING
    # ======================================

    def test_01_load_valid_dataset(self):

        dataset, dataset_hash = load_dataset(
            self.dataset_path,
            self.report_path
        )

        self.assertEqual(len(dataset.cases), 50)

        self.assertEqual(
            dataset_hash,
            self.dataset_hash
        )

    # ======================================
    # T02 - DATASET HASH MISMATCH
    # ======================================

    def test_02_hash_mismatch(self):

        self.dataset_path.write_bytes(
            self.dataset_bytes + b"\n"
        )

        with self.assertRaises(ValueError):

            load_dataset(
                self.dataset_path,
                self.report_path
            )

    # ======================================
    # T03 - MISSING DATASET
    # ======================================

    def test_03_missing_dataset(self):

        self.dataset_path.unlink()

        with self.assertRaises(FileNotFoundError):

            load_dataset(
                self.dataset_path,
                self.report_path
            )

    # ======================================
    # T04 - INSERT ALL 50 CASES
    # ======================================

    def test_04_seed_all_cases(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        self.assertEqual(
            self.get_count("investigation_cases"),
            50
        )

    # ======================================
    # T05 - VEHICLE NORMALIZATION
    # ======================================

    def test_05_vehicle_normalization(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        expected = {
            (
                case.vehicle.make,
                case.vehicle.model,
                case.vehicle.model_year,
                case.vehicle.vehicle_category
            )
            for case in self.dataset.cases
        }

        self.assertEqual(
            self.get_count("vehicles"),
            len(expected)
        )

    # ======================================
    # T06 - SYSTEM NORMALIZATION
    # ======================================

    def test_06_system_normalization(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        expected = {
            (
                case.system.value,
                case.component
            )
            for case in self.dataset.cases
        }

        self.assertEqual(
            self.get_count("vehicle_systems"),
            len(expected)
        )

    # ======================================
    # T07 - STANDARD REFERENCES
    # ======================================

    def test_07_standard_references(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        expected = sum(
            len(case.standard_references)
            for case in self.dataset.cases
        )

        self.assertEqual(
            self.get_count(
                "case_standard_references"
            ),
            expected
        )

    # ======================================
    # T08 - IDEMPOTENT SEEDING
    # ======================================

    def test_08_idempotent_seeding(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        tables = [
            "vehicles",
            "vehicle_systems",
            "investigation_cases",
            "case_standard_references"
        ]

        before = {
            table: self.get_count(table)
            for table in tables
        }

        result = seed_database(
            self.dataset,
            self.db_path
        )

        after = {
            table: self.get_count(table)
            for table in tables
        }

        self.assertEqual(before, after)

        self.assertEqual(
            result["seeding_status"],
            "already_seeded"
        )

        self.assertEqual(
            result["statistics"]["cases_inserted"],
            0
        )

    # ======================================
    # T09 - EXISTING CASE CONFLICT
    # ======================================

    def test_09_case_conflict(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        with database_session(
            self.db_path
        ) as connection:

            connection.execute(
                """
                UPDATE investigation_cases
                SET severity = ?
                WHERE case_id = ?
                """,
                ("low", "INV-001")
            )

        with self.assertRaises(SeedConflictError):

            seed_database(
                self.dataset,
                self.db_path
            )

        with database_session(
            self.db_path,
            read_only=True
        ) as connection:

            row = connection.execute(
                """
                SELECT severity
                FROM investigation_cases
                WHERE case_id = ?
                """,
                ("INV-001",)
            ).fetchone()

        self.assertEqual(row["severity"], "low")

    # ======================================
    # T10 - STANDARD REFERENCE CONFLICT
    # ======================================

    def test_10_reference_conflict(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        with database_session(
            self.db_path
        ) as connection:

            connection.execute(
                """
                UPDATE case_standard_references
                SET relevance_note = ?
                WHERE case_id = ?
                """,
                (
                    "Modified reference note",
                    "INV-001"
                )
            )

        with self.assertRaises(SeedConflictError):

            seed_database(
                self.dataset,
                self.db_path
            )

    # ======================================
    # T11 - TRANSACTION ROLLBACK
    # ======================================

    def test_11_transaction_rollback(self):

        original_function = insert_or_verify_case

        def simulated_failure(*args, **kwargs):

            case = kwargs.get("case")

            if case is None:

                for argument in args:

                    if (
                        getattr(
                            argument,
                            "case_id",
                            None
                        ) is not None
                    ):

                        case = argument
                        break

                    if (
                        isinstance(argument, dict)
                        and "case_id" in argument
                    ):

                        case = argument
                        break

            if isinstance(case, dict):
                case_id = case.get("case_id")
            else:
                case_id = getattr(
                    case, "case_id", None
                )

            if case_id == "INV-010":

                raise RuntimeError(
                    "Simulated insertion failure"
                )

            return original_function(
                *args,
                **kwargs
            )

        with patch(
            "database.seed_data.insert_or_verify_case",
            side_effect=simulated_failure
        ):

            with self.assertRaises(RuntimeError):

                seed_database(
                    self.dataset,
                    self.db_path
                )

        for table in [
            "vehicles",
            "vehicle_systems",
            "investigation_cases",
            "case_standard_references"
        ]:

            self.assertEqual(
                self.get_count(table),
                0
            )

    # ======================================
    # T12 - DATABASE INTEGRITY
    # ======================================

    def test_12_database_integrity(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        report = inspect_database(
            self.db_path
        )

        self.assertTrue(
            report["validation_passed"]
        )

        self.assertEqual(
            report["integrity_check"],
            "ok"
        )

        self.assertEqual(
            report["foreign_key_violation_count"],
            0
        )

    # ======================================
    # T13 - PRESERVE EXISTING DATA
    # ======================================

    def test_13_preserve_existing_data(self):

        with database_session(
            self.db_path
        ) as connection:

            connection.execute(
                """
                INSERT INTO vehicles (
                    make,
                    model,
                    model_year,
                    vehicle_category
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    "Synthetic Motors",
                    "Additional Prototype",
                    2025,
                    "M1"
                )
            )

        seed_database(
            self.dataset,
            self.db_path
        )

        with database_session(
            self.db_path,
            read_only=True
        ) as connection:

            row = connection.execute(
                """
                SELECT COUNT(*)
                FROM vehicles
                WHERE model = ?
                """,
                ("Additional Prototype",)
            ).fetchone()

        self.assertEqual(row[0], 1)

    # ======================================
    # T14 - DISTRIBUTION VALIDATION
    # ======================================

    def test_14_distributions(self):

        seed_database(
            self.dataset,
            self.db_path
        )

        with database_session(
            self.db_path,
            read_only=True
        ) as connection:

            system_rows = connection.execute(
                """
                SELECT
                    s.system_name,
                    COUNT(*) AS case_count
                FROM investigation_cases c
                JOIN vehicle_systems s
                    ON c.system_id = s.system_id
                GROUP BY s.system_name
                """
            ).fetchall()

            status_rows = connection.execute(
                """
                SELECT
                    status,
                    COUNT(*) AS case_count
                FROM investigation_cases
                GROUP BY status
                """
            ).fetchall()

        systems = {
            row[0]: row[1]
            for row in system_rows
        }

        statuses = {
            row[0]: row[1]
            for row in status_rows
        }

        self.assertEqual(
            systems,
            EXPECTED_DISTRIBUTION
        )

        self.assertEqual(
            statuses,
            EXPECTED_STATUS_DISTRIBUTION
        )

    # ======================================
    # T15 - REJECT INVALID PROVENANCE
    # ======================================

    def test_15_invalid_provenance(self):

        invalid_dataset = (
            self.dataset.model_copy(deep=True)
        )

        invalid_dataset.cases[0].source_type = (
            "real_oem"
        )

        with self.assertRaises(ValidationError):

            seed_database(
                invalid_dataset,
                self.db_path
            )

        self.assertEqual(
            self.get_count("investigation_cases"),
            0
        )

    # ======================================
    # T16 - MISSING DATABASE
    # ======================================

    def test_16_missing_database(self):

        missing_db = self.root / "missing.db"

        with self.assertRaises(FileNotFoundError):

            seed_database(
                self.dataset,
                missing_db
            )

        self.assertFalse(missing_db.exists())


if __name__ == "__main__":

    unittest.main(verbosity=2)
