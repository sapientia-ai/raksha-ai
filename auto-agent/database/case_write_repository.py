
"""
Transactional case write repository.

Automotive Engineering Issue Investigation Agent.

Version: 1.0.0

Internal repository only.
Human approval must be verified by the service layer
before invoking this repository.
"""

import re
import sqlite3
import time

from datetime import datetime, timezone
from typing import Callable

from database.db_config import get_connection

from database.case_creation_schemas import (
    CaseCreationInput,
    CaseCreationResponse,
    DuplicateCandidate
)

from database.duplicate_detector import (
    AutomotiveDuplicateDetector,
    DuplicateDetectionError
)


# ==================================================
# 1. Configuration
# ==================================================

REPOSITORY_VERSION = "1.0.0"

CASE_ID_PATTERN = re.compile(
    r"^INV-(\d{3,})$"
)


# ==================================================
# 2. Repository exceptions
# ==================================================

class CaseWriteRepositoryError(RuntimeError):
    """Controlled case write failure."""


# ==================================================
# 3. Transactional repository
# ==================================================

class AutomotiveCaseWriteRepository:

    def __init__(
        self,
        duplicate_detector=None,
        connection_factory: Callable | None = None
    ):

        self.duplicate_detector = (
            duplicate_detector
            if duplicate_detector is not None
            else AutomotiveDuplicateDetector()
        )

        self.connection_factory = (
            connection_factory
            if connection_factory is not None
            else lambda: get_connection(
                read_only=False
            )
        )

    # ----------------------------------------------
    # Generate UTC timestamp
    # ----------------------------------------------

    @staticmethod
    def _utc_timestamp() -> str:

        return datetime.now(
            timezone.utc
        ).isoformat()

    # ----------------------------------------------
    # Generate next investigation ID
    # ----------------------------------------------

    def _generate_case_id(
        self,
        connection: sqlite3.Connection
    ) -> str:

        rows = connection.execute("""
            SELECT case_id
            FROM investigation_cases
        """).fetchall()

        maximum_id = 0

        for row in rows:

            existing_id = row[0]

            match = CASE_ID_PATTERN.fullmatch(
                existing_id
            )

            if match is None:

                raise CaseWriteRepositoryError(
                    "Unexpected existing case ID format."
                )

            numeric_id = int(match.group(1))

            maximum_id = max(
                maximum_id,
                numeric_id
            )

        next_id = maximum_id + 1

        return f"INV-{next_id:03d}"

    # ----------------------------------------------
    # Resolve existing vehicle or create new vehicle
    # ----------------------------------------------

    def _resolve_vehicle(
        self,
        connection: sqlite3.Connection,
        case: CaseCreationInput,
        timestamp: str
    ) -> tuple[int, bool]:

        vehicle = case.vehicle

        parameters = (
            vehicle.make,
            vehicle.model,
            vehicle.model_year,
            vehicle.vehicle_category.value
        )

        rows = connection.execute("""
            SELECT vehicle_id
            FROM vehicles
            WHERE make COLLATE NOCASE = ?
              AND model COLLATE NOCASE = ?
              AND model_year = ?
              AND vehicle_category = ?
        """, parameters).fetchall()

        if len(rows) > 1:

            raise CaseWriteRepositoryError(
                "Ambiguous vehicle identity."
            )

        if rows:

            return int(rows[0][0]), False

        cursor = connection.execute("""
            INSERT INTO vehicles (
                make,
                model,
                model_year,
                vehicle_category,
                created_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            *parameters,
            timestamp
        ))

        return int(cursor.lastrowid), True

    # ----------------------------------------------
    # Resolve system and component
    # ----------------------------------------------

    def _resolve_system(
        self,
        connection: sqlite3.Connection,
        case: CaseCreationInput
    ) -> tuple[int, bool]:

        parameters = (
            case.system.value,
            case.component
        )

        rows = connection.execute("""
            SELECT system_id
            FROM vehicle_systems
            WHERE system_name COLLATE NOCASE = ?
              AND component COLLATE NOCASE = ?
        """, parameters).fetchall()

        if len(rows) > 1:

            raise CaseWriteRepositoryError(
                "Ambiguous system identity."
            )

        if rows:

            return int(rows[0][0]), False

        cursor = connection.execute("""
            INSERT INTO vehicle_systems (
                system_name,
                component,
                description
            )
            VALUES (?, ?, ?)
        """, (
            case.system.value,
            case.component,
            "User-reported component registration."
        ))

        return int(cursor.lastrowid), True

    # ----------------------------------------------
    # Insert investigation
    # ----------------------------------------------

    def _insert_case(
        self,
        connection: sqlite3.Connection,
        case_id: str,
        vehicle_id: int,
        system_id: int,
        case: CaseCreationInput,
        timestamp: str
    ):

        connection.execute("""
            INSERT INTO investigation_cases (
                case_id,
                vehicle_id,
                system_id,
                issue_title,
                issue_description,
                operating_conditions,
                severity,
                root_cause,
                root_cause_status,
                corrective_action,
                status,
                source_type,
                created_at,
                updated_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?
            )
        """, (
            case_id,
            vehicle_id,
            system_id,
            case.issue_title,
            case.issue_description,
            case.operating_conditions,
            case.severity.value,
            None,
            "unknown",
            None,
            "open",
            "user_reported",
            timestamp,
            timestamp
        ))

    # ----------------------------------------------
    # Insert candidate standard references
    # ----------------------------------------------

    def _insert_standard_references(
        self,
        connection: sqlite3.Connection,
        case_id: str,
        case: CaseCreationInput
    ) -> int:

        inserted_count = 0

        for reference in case.standard_references:

            connection.execute("""
                INSERT INTO case_standard_references (
                    case_id,
                    standard_id,
                    clause,
                    relevance_note,
                    verification_status
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                case_id,
                reference.standard_id,
                reference.clause,
                reference.relevance_note,
                "candidate"
            ))

            inserted_count += 1

        return inserted_count

    # ----------------------------------------------
    # Verify inserted records
    # ----------------------------------------------

    def _verify_insert(
        self,
        connection: sqlite3.Connection,
        case_id: str,
        vehicle_id: int,
        system_id: int,
        expected_reference_count: int
    ):

        row = connection.execute("""
            SELECT
                vehicle_id,
                system_id,
                status,
                root_cause_status,
                root_cause,
                corrective_action,
                source_type
            FROM investigation_cases
            WHERE case_id = ?
        """, (case_id,)).fetchone()

        expected = (
            vehicle_id,
            system_id,
            "open",
            "unknown",
            None,
            None,
            "user_reported"
        )

        if row is None or tuple(row) != expected:

            raise CaseWriteRepositoryError(
                "Inserted investigation verification failed."
            )

        reference_count = connection.execute("""
            SELECT COUNT(*)
            FROM case_standard_references
            WHERE case_id = ?
              AND verification_status = 'candidate'
        """, (case_id,)).fetchone()[0]

        if reference_count != expected_reference_count:

            raise CaseWriteRepositoryError(
                "Standard reference verification failed."
            )

        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:

            raise CaseWriteRepositoryError(
                "Database foreign key verification failed."
            )

    # ----------------------------------------------
    # Structured result
    # ----------------------------------------------

    @staticmethod
    def _build_result(
        response: CaseCreationResponse,
        start: float,
        transaction_status: str,
        metadata: dict | None = None
    ) -> dict:

        return {
            "repository_version":
                REPOSITORY_VERSION,

            "transaction_status":
                transaction_status,

            "latency_ms": round(
                (time.perf_counter() - start)
                * 1000,
                3
            ),

            "response": response.model_dump(
                mode="json"
            ),

            "metadata": metadata or {}
        }

    # ----------------------------------------------
    # Main internal write operation
    # ----------------------------------------------

    def create_case(
        self,
        case: CaseCreationInput
    ) -> dict:

        start = time.perf_counter()

        if not isinstance(
            case,
            CaseCreationInput
        ):

            raise TypeError(
                "Expected CaseCreationInput."
            )

        # Revalidate mutable input models.

        case = CaseCreationInput.model_validate(
            case.model_dump(mode="python")
        )

        connection = None

        try:

            connection = self.connection_factory()

            if connection.in_transaction:

                raise CaseWriteRepositoryError(
                    "Expected a fresh database connection."
                )

            connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            foreign_keys_enabled = (
                connection.execute(
                    "PRAGMA foreign_keys"
                ).fetchone()[0]
            )

            if foreign_keys_enabled != 1:

                raise CaseWriteRepositoryError(
                    "Foreign key enforcement is disabled."
                )

            # Acquire SQLite write reservation
            # before checking for duplicates.

            connection.execute(
                "BEGIN IMMEDIATE"
            )

            # --------------------------------------
            # Atomic duplicate recheck
            # --------------------------------------

            duplicate_result = (
                self.duplicate_detector.detect(
                    case,
                    connection=connection
                )
            )

            if duplicate_result["duplicate_found"]:

                response = CaseCreationResponse(
                    status="duplicate_detected",

                    message=(
                        "A potential duplicate "
                        "investigation already exists."
                    ),

                    case_created=False,

                    approval_required=False,

                    duplicate_cases=[
                        DuplicateCandidate.model_validate(
                            item
                        )
                        for item in duplicate_result[
                            "duplicate_cases"
                        ]
                    ]
                )

                connection.rollback()

                return self._build_result(
                    response,
                    start,
                    "rolled_back",
                    {
                        "duplicate_recheck_passed":
                            False
                    }
                )

            # --------------------------------------
            # Resolve foreign key entities
            # --------------------------------------

            timestamp = self._utc_timestamp()

            vehicle_id, vehicle_created = (
                self._resolve_vehicle(
                    connection,
                    case,
                    timestamp
                )
            )

            system_id, system_created = (
                self._resolve_system(
                    connection,
                    case
                )
            )

            # --------------------------------------
            # Generate and insert investigation
            # --------------------------------------

            case_id = self._generate_case_id(
                connection
            )

            self._insert_case(
                connection,
                case_id,
                vehicle_id,
                system_id,
                case,
                timestamp
            )

            reference_count = (
                self._insert_standard_references(
                    connection,
                    case_id,
                    case
                )
            )

            # --------------------------------------
            # Verify before commit
            # --------------------------------------

            self._verify_insert(
                connection,
                case_id,
                vehicle_id,
                system_id,
                reference_count
            )

            response = CaseCreationResponse(
                status="created",

                message=(
                    "Investigation successfully created."
                ),

                case_created=True,

                approval_required=False,

                case_id=case_id
            )

            result = self._build_result(
                response,
                start,
                "committed",
                {
                    "vehicle_id": vehicle_id,

                    "system_id": system_id,

                    "vehicle_created":
                        vehicle_created,

                    "system_created":
                        system_created,

                    "standard_reference_count":
                        reference_count,

                    "duplicate_recheck_passed":
                        True,

                    "database_verification_passed":
                        True,

                    "created_at": timestamp
                }
            )

            connection.commit()

            result["latency_ms"] = round(
                (time.perf_counter() - start)
                * 1000,
                3
            )

            return result

        except Exception as exc:

            # Fail closed for database errors,
            # duplicate detector errors and
            # unexpected application errors.

            transaction_status = "not_started"

            if connection is not None:

                try:

                    if connection.in_transaction:

                        connection.rollback()

                        transaction_status = (
                            "rolled_back"
                        )

                    else:

                        transaction_status = (
                            "not_active"
                        )

                except sqlite3.Error:

                    transaction_status = (
                        "rollback_failed"
                    )

            if isinstance(
                exc,
                DuplicateDetectionError
            ):

                error_code = (
                    "DUPLICATE_CHECK_FAILED"
                )

            elif isinstance(
                exc,
                sqlite3.IntegrityError
            ):

                error_code = (
                    "DATABASE_INTEGRITY_ERROR"
                )

            elif isinstance(
                exc,
                sqlite3.OperationalError
            ):

                error_code = (
                    "DATABASE_OPERATION_ERROR"
                )

            elif isinstance(
                exc,
                CaseWriteRepositoryError
            ):

                error_code = (
                    "REPOSITORY_VALIDATION_ERROR"
                )

            else:

                error_code = (
                    "CASE_WRITE_FAILED"
                )

            response = CaseCreationResponse(
                status="error",

                message=(
                    "Unable to create investigation. "
                    "Verify database state before retrying."
                ),

                case_created=False,

                approval_required=False,

                error_code=error_code
            )

            return self._build_result(
                response,
                start,
                transaction_status,
                {
                    "error_type":
                        type(exc).__name__
                }
            )

        finally:

            if connection is not None:

                connection.close()
