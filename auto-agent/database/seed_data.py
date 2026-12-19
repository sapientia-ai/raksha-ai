
"""
Transactional seeding of synthetic automotive investigation cases.

Features:
- Dataset hash verification
- Pydantic validation
- Parameterized SQL
- Idempotent insertion
- Conflict detection
- Transaction rollback
- Database quality reporting
"""

import json
import time
import hashlib
import sqlite3

from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

from database.db_config import (
    PROJECT_ROOT,
    DATABASE_PATH,
    database_session
)

from database.initialize_db import (
    inspect_database
)

from database.seed_schemas import (
    SyntheticDataset,
    SyntheticInvestigationCase
)

from database.generate_dataset import (
    OUTPUT_FILE,
    REPORT_FILE,
    validate_distribution,
    atomic_write
)


# ==========================================
# 1. CONFIGURATION
# ==========================================

SEED_VERSION = "1.0.0"

SEED_REPORT_FILE = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "database_seeding_report.json"
)

TABLES = (
    "vehicles",
    "vehicle_systems",
    "investigation_cases",
    "case_standard_references"
)


class SeedConflictError(RuntimeError):
    """Raised when existing data conflicts with seed data."""


# ==========================================
# 2. LOAD AND VALIDATE DATASET
# ==========================================

def load_dataset(
    dataset_path: Path = OUTPUT_FILE,
    report_path: Path = REPORT_FILE
) -> tuple[SyntheticDataset, str]:

    dataset_path = Path(dataset_path)

    report_path = Path(report_path)

    if not dataset_path.is_file():

        raise FileNotFoundError(
            "Synthetic dataset was not found."
        )

    if not report_path.is_file():

        raise FileNotFoundError(
            "Dataset quality report was not found."
        )

    dataset_bytes = dataset_path.read_bytes()

    actual_hash = hashlib.sha256(
        dataset_bytes
    ).hexdigest()

    quality_report = json.loads(
        report_path.read_text(encoding="utf-8")
    )

    expected_hash = quality_report.get(
        "dataset_sha256"
    )

    if actual_hash != expected_hash:

        raise ValueError(
            "Dataset SHA-256 verification failed."
        )

    dataset = SyntheticDataset.model_validate_json(
        dataset_bytes
    )

    validate_distribution(dataset)

    return dataset, actual_hash


# ==========================================
# 3. DATABASE ROW COUNTS
# ==========================================

def get_table_counts(
    connection: sqlite3.Connection
) -> dict:

    counts = {}

    # Table names are from a fixed internal
    # allowlist, not from user input.

    for table in TABLES:

        counts[table] = connection.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]

    return counts


# ==========================================
# 4. VEHICLE MASTER DATA
# ==========================================

def get_or_create_vehicle(
    connection: sqlite3.Connection,
    case: SyntheticInvestigationCase
) -> tuple[int, bool]:

    vehicle = case.vehicle

    values = (
        vehicle.make,
        vehicle.model,
        vehicle.model_year,
        vehicle.vehicle_category
    )

    existing = connection.execute(
        """
        SELECT vehicle_id
        FROM vehicles
        WHERE make = ?
          AND model = ?
          AND model_year = ?
          AND vehicle_category = ?
        """,
        values
    ).fetchone()

    if existing is not None:

        return existing["vehicle_id"], False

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
        values
    )

    return cursor.lastrowid, True


# ==========================================
# 5. SYSTEM MASTER DATA
# ==========================================

def get_or_create_system(
    connection: sqlite3.Connection,
    case: SyntheticInvestigationCase
) -> tuple[int, bool]:

    values = (
        case.system.value,
        case.component
    )

    existing = connection.execute(
        """
        SELECT system_id
        FROM vehicle_systems
        WHERE system_name = ?
          AND component = ?
        """,
        values
    ).fetchone()

    if existing is not None:

        return existing["system_id"], False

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
            case.system.value,
            case.component,
            f"Synthetic {case.component} component"
        )
    )

    return cursor.lastrowid, True


# ==========================================
# 6. BUILD CASE VALUES
# ==========================================

def build_case_values(
    case: SyntheticInvestigationCase,
    vehicle_id: int,
    system_id: int
) -> dict:

    return {
        "case_id": case.case_id,
        "vehicle_id": vehicle_id,
        "system_id": system_id,
        "issue_title": case.issue_title,
        "issue_description": case.issue_description,
        "operating_conditions": case.operating_conditions,
        "severity": case.severity.value,
        "root_cause": case.root_cause,
        "root_cause_status": case.root_cause_status.value,
        "corrective_action": case.corrective_action,
        "status": case.status.value,
        "source_type": case.source_type
    }


# ==========================================
# 7. INSERT OR VERIFY INVESTIGATION CASE
# ==========================================

def insert_or_verify_case(
    connection: sqlite3.Connection,
    case: SyntheticInvestigationCase,
    vehicle_id: int,
    system_id: int
) -> bool:

    expected = build_case_values(
        case,
        vehicle_id,
        system_id
    )

    existing = connection.execute(
        """
        SELECT *
        FROM investigation_cases
        WHERE case_id = ?
        """,
        (case.case_id,)
    ).fetchone()

    if existing is not None:

        conflicting_fields = [
            field
            for field, value in expected.items()
            if existing[field] != value
        ]

        if conflicting_fields:

            raise SeedConflictError(
                f"Case {case.case_id} conflicts "
                f"in fields: {conflicting_fields}"
            )

        return False

    connection.execute(
        """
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
            source_type
        )
        VALUES (
            :case_id,
            :vehicle_id,
            :system_id,
            :issue_title,
            :issue_description,
            :operating_conditions,
            :severity,
            :root_cause,
            :root_cause_status,
            :corrective_action,
            :status,
            :source_type
        )
        """,
        expected
    )

    return True


# ==========================================
# 8. STANDARD REFERENCES
# ==========================================

def insert_or_verify_references(
    connection: sqlite3.Connection,
    case: SyntheticInvestigationCase,
    case_inserted: bool
) -> tuple[int, int]:

    expected = {
        (
            reference.standard_id,
            reference.clause
        ): (
            reference.relevance_note,
            reference.verification_status
        )
        for reference in case.standard_references
    }

    existing_rows = connection.execute(
        """
        SELECT
            standard_id,
            clause,
            relevance_note,
            verification_status
        FROM case_standard_references
        WHERE case_id = ?
        """,
        (case.case_id,)
    ).fetchall()

    existing = {
        (
            row["standard_id"],
            row["clause"]
        ): (
            row["relevance_note"],
            row["verification_status"]
        )
        for row in existing_rows
    }

    if not case_inserted:

        if existing != expected:

            raise SeedConflictError(
                f"Standard references conflict "
                f"for case {case.case_id}."
            )

        return 0, len(existing)

    for reference in case.standard_references:

        connection.execute(
            """
            INSERT INTO case_standard_references (
                case_id,
                standard_id,
                clause,
                relevance_note,
                verification_status
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                case.case_id,
                reference.standard_id,
                reference.clause,
                reference.relevance_note,
                reference.verification_status
            )
        )

    return len(expected), 0


# ==========================================
# 9. VALIDATE SEEDED RECORDS
# ==========================================

def validate_seeded_records(
    connection: sqlite3.Connection,
    dataset: SyntheticDataset
) -> dict:

    expected_ids = [
        case.case_id
        for case in dataset.cases
    ]

    placeholders = ",".join(
        "?" for _ in expected_ids
    )

    rows = connection.execute(
        f"""
        SELECT
            c.case_id,
            c.source_type,
            c.status,
            c.severity,
            c.root_cause_status,
            s.system_name
        FROM investigation_cases AS c
        JOIN vehicle_systems AS s
            ON c.system_id = s.system_id
        JOIN vehicles AS v
            ON c.vehicle_id = v.vehicle_id
        WHERE c.case_id IN ({placeholders})
        """,
        expected_ids
    ).fetchall()

    actual_ids = {
        row["case_id"]
        for row in rows
    }

    if actual_ids != set(expected_ids):

        raise RuntimeError(
            "Seeded case ID verification failed."
        )

    if any(
        row["source_type"] != "synthetic"
        for row in rows
    ):

        raise RuntimeError(
            "Synthetic provenance verification failed."
        )

    actual_systems = Counter(
        row["system_name"]
        for row in rows
    )

    expected_systems = Counter(
        case.system.value
        for case in dataset.cases
    )

    if actual_systems != expected_systems:

        raise RuntimeError(
            "Seeded system distribution mismatch."
        )

    actual_statuses = Counter(
        row["status"]
        for row in rows
    )

    expected_statuses = Counter(
        case.status.value
        for case in dataset.cases
    )

    if actual_statuses != expected_statuses:

        raise RuntimeError(
            "Seeded status distribution mismatch."
        )

    reference_count = connection.execute(
        f"""
        SELECT COUNT(*)
        FROM case_standard_references
        WHERE case_id IN ({placeholders})
        """,
        expected_ids
    ).fetchone()[0]

    expected_reference_count = sum(
        len(case.standard_references)
        for case in dataset.cases
    )

    if reference_count != expected_reference_count:

        raise RuntimeError(
            "Standard reference count mismatch."
        )

    foreign_key_violations = connection.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if foreign_key_violations:

        raise RuntimeError(
            "Foreign-key integrity check failed."
        )

    integrity = [
        row[0]
        for row in connection.execute(
            "PRAGMA integrity_check"
        ).fetchall()
    ]

    if integrity != ["ok"]:

        raise RuntimeError(
            "Database integrity check failed."
        )

    return {
        "verified_case_count": len(rows),

        "verified_reference_count": reference_count,

        "system_distribution": dict(actual_systems),

        "status_distribution": dict(actual_statuses),

        "severity_distribution": dict(Counter(
            row["severity"]
            for row in rows
        )),

        "root_cause_status_distribution": dict(
            Counter(
                row["root_cause_status"]
                for row in rows
            )
        ),

        "foreign_key_violation_count": 0,

        "integrity_check": integrity,

        "validation_passed": True
    }


# ==========================================
# 10. TRANSACTIONAL SEEDING
# ==========================================

def seed_database(
    dataset: SyntheticDataset,
    db_path: Path = DATABASE_PATH
) -> dict:

    start = time.perf_counter()

    # Revalidate a snapshot of the supplied model.
    # This also catches invalid changes made
    # after its original construction.

    dataset = SyntheticDataset.model_validate(
        dataset.model_dump(mode="json")
    )

    validate_distribution(dataset)

    database_report = inspect_database(db_path)

    if not database_report["validation_passed"]:

        raise RuntimeError(
            "Initialize a valid database before seeding."
        )

    statistics = {
        "vehicles_inserted": 0,
        "vehicles_reused": 0,
        "systems_inserted": 0,
        "systems_reused": 0,
        "cases_inserted": 0,
        "cases_unchanged": 0,
        "references_inserted": 0,
        "references_unchanged": 0
    }

    with database_session(
        db_path=db_path,
        read_only=False
    ) as connection:

        # Acquire the write transaction before
        # checking or inserting any records.

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        before_counts = get_table_counts(
            connection
        )

        for case in dataset.cases:

            vehicle_id, vehicle_inserted = (
                get_or_create_vehicle(
                    connection,
                    case
                )
            )

            system_id, system_inserted = (
                get_or_create_system(
                    connection,
                    case
                )
            )

            case_inserted = insert_or_verify_case(
                connection,
                case,
                vehicle_id,
                system_id
            )

            references_inserted, references_unchanged = (
                insert_or_verify_references(
                    connection,
                    case,
                    case_inserted
                )
            )

            statistics[
                "vehicles_inserted"
                if vehicle_inserted
                else "vehicles_reused"
            ] += 1

            statistics[
                "systems_inserted"
                if system_inserted
                else "systems_reused"
            ] += 1

            statistics[
                "cases_inserted"
                if case_inserted
                else "cases_unchanged"
            ] += 1

            statistics["references_inserted"] += (
                references_inserted
            )

            statistics["references_unchanged"] += (
                references_unchanged
            )

        # Verify all records before committing.
        # Any exception triggers rollback.

        validation = validate_seeded_records(
            connection,
            dataset
        )

        after_counts = get_table_counts(
            connection
        )

    # Reaching this point means database_session
    # completed the transaction successfully.

    return {
        "seed_version": SEED_VERSION,

        "dataset_version": dataset.dataset_version,

        "database_path": str(
            Path(db_path).resolve()
        ),

        "seeding_status": (
            "seeded"
            if statistics["cases_inserted"] > 0
            else "already_seeded"
        ),

        "transaction_status": "committed",

        "dataset_case_count": len(dataset.cases),

        "statistics": statistics,

        "before_counts": before_counts,

        "after_counts": after_counts,

        "validation": validation,

        "execution_ms": round(
            (time.perf_counter() - start) * 1000,
            3
        ),

        "executed_at": datetime.now(
            timezone.utc
        ).isoformat()
    }


# ==========================================
# 11. MAIN EXECUTION
# ==========================================

def main():

    dataset, dataset_hash = load_dataset()

    report = seed_database(dataset)

    report["dataset_sha256"] = dataset_hash

    atomic_write(
        SEED_REPORT_FILE,
        (
            json.dumps(
                report,
                indent=4,
                ensure_ascii=False
            ) + "\n"
        ).encode("utf-8")
    )

    print("\n" + "=" * 70)

    print("DATABASE SEEDING REPORT")

    print("=" * 70)

    print(json.dumps(report, indent=4))

    print(
        f"\nReport saved: {SEED_REPORT_FILE}"
    )


if __name__ == "__main__":

    main()
