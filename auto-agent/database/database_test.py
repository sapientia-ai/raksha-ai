
"""
Unit tests for the investigation database.

All tests use isolated temporary databases.
The actual project database is not modified.
"""

import sqlite3
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from database.db_config import (
    SCHEMA_VERSION,
    database_session
)

from database.initialize_db import (
    initialize_database,
    inspect_database,
    EXPECTED_TABLES,
    EXPECTED_INDEXES
)


class TestInvestigationDatabase(unittest.TestCase):

    # ======================================
    # TEST SETUP AND CLEANUP
    # ======================================

    def setUp(self):

        self.temp_directory = TemporaryDirectory()

        self.addCleanup(
            self.temp_directory.cleanup
        )

        self.db_path = (
            Path(self.temp_directory.name)
            / "test_investigations.db"
        )

        self.report = initialize_database(
            self.db_path
        )


    # ======================================
    # TEST DATA HELPERS
    # ======================================

    def insert_vehicle(self, connection):

        cursor = connection.execute(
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
                "Prototype A",
                2025,
                "M1"
            )
        )

        return cursor.lastrowid


    def insert_system(self, connection):

        cursor = connection.execute(
            """
            INSERT INTO vehicle_systems (
                system_name,
                component,
                description
            )
            VALUES (?, ?, ?)
            """,
            (
                "ADAS",
                "AEBS",
                "Synthetic emergency braking system"
            )
        )

        return cursor.lastrowid


    def insert_case(
        self,
        connection,
        vehicle_id,
        system_id,
        case_id="TEST-001",
        severity="high",
        root_cause_status="unknown"
    ):

        connection.execute(
            """
            INSERT INTO investigation_cases (
                case_id,
                vehicle_id,
                system_id,
                issue_title,
                issue_description,
                severity,
                root_cause_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                vehicle_id,
                system_id,
                "Unexpected braking",
                "Synthetic braking investigation",
                severity,
                root_cause_status
            )
        )


    def insert_reference(self, connection):

        connection.execute(
            """
            INSERT INTO case_standard_references (
                case_id,
                standard_id,
                clause,
                relevance_note
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                "TEST-001",
                "AIS-185",
                "",
                "Synthetic candidate reference"
            )
        )


    def prepare_case(self, connection):

        vehicle_id = self.insert_vehicle(
            connection
        )

        system_id = self.insert_system(
            connection
        )

        self.insert_case(
            connection,
            vehicle_id,
            system_id
        )


    # ======================================
    # T01: DATABASE CREATION
    # ======================================

    def test_01_database_created(self):

        self.assertTrue(
            self.db_path.is_file()
        )


    # ======================================
    # T02: EXPECTED TABLES
    # ======================================

    def test_02_expected_tables(self):

        self.assertEqual(
            set(self.report["tables"]),
            EXPECTED_TABLES
        )


    # ======================================
    # T03: EXPECTED INDEXES
    # ======================================

    def test_03_expected_indexes(self):

        self.assertEqual(
            set(self.report["indexes"]),
            EXPECTED_INDEXES
        )


    # ======================================
    # T04: SCHEMA VERSION
    # ======================================

    def test_04_schema_version(self):

        self.assertEqual(
            self.report["schema_version"],
            SCHEMA_VERSION
        )


    # ======================================
    # T05: DATABASE INTEGRITY
    # ======================================

    def test_05_database_integrity(self):

        self.assertEqual(
            self.report["integrity_check"],
            ["ok"]
        )

        self.assertTrue(
            self.report["validation_passed"]
        )


    # ======================================
    # T06: FOREIGN KEYS ENABLED
    # ======================================

    def test_06_foreign_keys_enabled(self):

        with database_session(
            self.db_path
        ) as connection:

            enabled = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]

        self.assertEqual(enabled, 1)


    # ======================================
    # T07: VALID VEHICLE INSERTION
    # ======================================

    def test_07_vehicle_insertion(self):

        with database_session(
            self.db_path
        ) as connection:

            vehicle_id = self.insert_vehicle(
                connection
            )

            row = connection.execute(
                """
                SELECT make, model
                FROM vehicles
                WHERE vehicle_id = ?
                """,
                (vehicle_id,)
            ).fetchone()

        self.assertEqual(
            row["make"],
            "Synthetic Motors"
        )

        self.assertEqual(
            row["model"],
            "Prototype A"
        )


    # ======================================
    # T08: DUPLICATE VEHICLE
    # ======================================

    def test_08_duplicate_vehicle(self):

        with database_session(
            self.db_path
        ) as connection:

            self.insert_vehicle(connection)

            with self.assertRaises(
                sqlite3.IntegrityError
            ):

                self.insert_vehicle(connection)


    # ======================================
    # T09: VALID SYSTEM INSERTION
    # ======================================

    def test_09_system_insertion(self):

        with database_session(
            self.db_path
        ) as connection:

            system_id = self.insert_system(
                connection
            )

        self.assertGreater(system_id, 0)


    # ======================================
    # T10: VALID CASE INSERTION
    # ======================================

    def test_10_case_insertion(self):

        with database_session(
            self.db_path
        ) as connection:

            self.prepare_case(connection)

            row = connection.execute(
                """
                SELECT *
                FROM investigation_cases
                WHERE case_id = ?
                """,
                ("TEST-001",)
            ).fetchone()

        self.assertEqual(
            row["status"],
            "open"
        )

        self.assertEqual(
            row["source_type"],
            "synthetic"
        )


    # ======================================
    # T11: INVALID SEVERITY
    # ======================================

    def test_11_invalid_severity(self):

        with database_session(
            self.db_path
        ) as connection:

            vehicle_id = self.insert_vehicle(
                connection
            )

            system_id = self.insert_system(
                connection
            )

            with self.assertRaises(
                sqlite3.IntegrityError
            ):

                self.insert_case(
                    connection,
                    vehicle_id,
                    system_id,
                    severity="extreme"
                )


    # ======================================
    # T12: INVALID FOREIGN KEY
    # ======================================

    def test_12_invalid_foreign_key(self):

        with database_session(
            self.db_path
        ) as connection:

            system_id = self.insert_system(
                connection
            )

            with self.assertRaises(
                sqlite3.IntegrityError
            ):

                self.insert_case(
                    connection,
                    vehicle_id=9999,
                    system_id=system_id
                )


    # ======================================
    # T13: INVALID ROOT CAUSE STATUS
    # ======================================

    def test_13_invalid_root_cause_status(self):

        with database_session(
            self.db_path
        ) as connection:

            vehicle_id = self.insert_vehicle(
                connection
            )

            system_id = self.insert_system(
                connection
            )

            # A confirmed root cause cannot
            # have an empty root_cause field.

            with self.assertRaises(
                sqlite3.IntegrityError
            ):

                self.insert_case(
                    connection,
                    vehicle_id,
                    system_id,
                    root_cause_status="confirmed"
                )


    # ======================================
    # T14: STANDARD REFERENCE
    # ======================================

    def test_14_standard_reference(self):

        with database_session(
            self.db_path
        ) as connection:

            self.prepare_case(connection)

            self.insert_reference(connection)

            row = connection.execute(
                """
                SELECT verification_status
                FROM case_standard_references
                WHERE case_id = ?
                """,
                ("TEST-001",)
            ).fetchone()

        self.assertEqual(
            row["verification_status"],
            "candidate"
        )


    # ======================================
    # T15: DUPLICATE STANDARD REFERENCE
    # ======================================

    def test_15_duplicate_reference(self):

        with database_session(
            self.db_path
        ) as connection:

            self.prepare_case(connection)

            self.insert_reference(connection)

            with self.assertRaises(
                sqlite3.IntegrityError
            ):

                self.insert_reference(connection)


    # ======================================
    # T16: TRANSACTION ROLLBACK
    # ======================================

    def test_16_transaction_rollback(self):

        with self.assertRaises(RuntimeError):

            with database_session(
                self.db_path
            ) as connection:

                self.insert_vehicle(connection)

                raise RuntimeError(
                    "Simulated transaction failure"
                )

        report = inspect_database(
            self.db_path
        )

        self.assertEqual(
            report["row_counts"]["vehicles"],
            0
        )


    # ======================================
    # T17: READ-ONLY ENFORCEMENT
    # ======================================

    def test_17_read_only_enforcement(self):

        with database_session(
            self.db_path,
            read_only=True
        ) as connection:

            with self.assertRaises(
                sqlite3.OperationalError
            ):

                self.insert_vehicle(connection)


    # ======================================
    # T18: REINITIALIZATION
    # ======================================

    def test_18_reinitialization(self):

        with database_session(
            self.db_path
        ) as connection:

            self.prepare_case(connection)

        report = initialize_database(
            self.db_path
        )

        self.assertEqual(
            report["initialization_status"],
            "existing_database_validated"
        )

        self.assertEqual(
            report["row_counts"]["investigation_cases"],
            1
        )


    # ======================================
    # T19: UNSUPPORTED SCHEMA VERSION
    # ======================================

    def test_19_unsupported_schema_version(self):

        with database_session(
            self.db_path
        ) as connection:

            connection.execute(
                "PRAGMA user_version = 999"
            )

        with self.assertRaises(RuntimeError):

            initialize_database(
                self.db_path
            )


if __name__ == "__main__":

    unittest.main(
        verbosity=2
    )
