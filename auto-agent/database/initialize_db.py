
"""
Initialize and validate the automotive investigation database.
"""

import json
import logging
import time

from pathlib import Path

from database.db_config import (
    DATABASE_PATH,
    SCHEMA_PATH,
    SCHEMA_VERSION,
    database_session
)


logger = logging.getLogger(__name__)


EXPECTED_TABLES = {
    "vehicles",
    "vehicle_systems",
    "investigation_cases",
    "case_standard_references"
}


EXPECTED_INDEXES = {
    "idx_cases_vehicle",
    "idx_cases_system",
    "idx_cases_severity",
    "idx_cases_status",
    "idx_cases_created_at",
    "idx_standard_reference"
}


# ==========================================
# 1. INSPECT DATABASE
# ==========================================

def inspect_database(
    db_path: Path = DATABASE_PATH
) -> dict:

    db_path = Path(db_path).resolve()

    with database_session(
        db_path=db_path,
        read_only=True
    ) as connection:

        table_rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        tables = {
            row["name"]
            for row in table_rows
        }

        index_rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        indexes = {
            row["name"]
            for row in index_rows
        }

        integrity_results = [
            row[0]
            for row in connection.execute(
                "PRAGMA integrity_check"
            ).fetchall()
        ]

        foreign_key_violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        schema_version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        foreign_keys_enabled = bool(
            connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]
        )

        row_counts = {}

        # Table names come from a fixed allowlist,
        # not from user or LLM input.
        for table in sorted(EXPECTED_TABLES):

            if table in tables:

                count = connection.execute(
                    f'SELECT COUNT(*) FROM "{table}"'
                ).fetchone()[0]

                row_counts[table] = count

    missing_tables = EXPECTED_TABLES - tables

    missing_indexes = EXPECTED_INDEXES - indexes

    integrity_passed = (
        integrity_results == ["ok"]
    )

    validation_passed = (
        not missing_tables
        and not missing_indexes
        and integrity_passed
        and not foreign_key_violations
        and foreign_keys_enabled
        and schema_version == SCHEMA_VERSION
    )

    return {
        "database_path": str(db_path),

        "database_size_bytes": (
            db_path.stat().st_size
        ),

        "schema_version": schema_version,

        "table_count": len(tables),

        "tables": sorted(tables),

        "index_count": len(indexes),

        "indexes": sorted(indexes),

        "missing_tables": sorted(missing_tables),

        "missing_indexes": sorted(missing_indexes),

        "row_counts": row_counts,

        "integrity_check": integrity_results,

        "foreign_keys_enabled": foreign_keys_enabled,

        "foreign_key_violation_count": len(
            foreign_key_violations
        ),

        "validation_passed": validation_passed
    }


# ==========================================
# 2. INITIALIZE DATABASE
# ==========================================

def initialize_database(
    db_path: Path = DATABASE_PATH
) -> dict:

    start = time.perf_counter()

    db_path = Path(db_path).resolve()

    if not SCHEMA_PATH.is_file():

        raise FileNotFoundError(
            "Database schema.sql was not found."
        )

    schema_sql = SCHEMA_PATH.read_text(
        encoding="utf-8"
    )

    if not schema_sql.strip():

        raise ValueError(
            "Database schema is empty."
        )

    database_existed = db_path.exists()

    with database_session(
        db_path=db_path,
        read_only=False
    ) as connection:

        existing_version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        if existing_version not in {
            0,
            SCHEMA_VERSION
        }:

            raise RuntimeError(
                "Unsupported database schema version. "
                "A migration is required."
            )

        existing_tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            """
        ).fetchall()

        if existing_version == 0 and existing_tables:

            raise RuntimeError(
                "Unversioned database already contains "
                "tables. Manual review is required."
            )

        # Apply schema only for a new database.
        # Existing versioned databases are validated,
        # not silently repaired or overwritten.

        if existing_version == 0:

            connection.executescript(
                "BEGIN IMMEDIATE;\n"
                + schema_sql
                + f"\nPRAGMA user_version = "
                  f"{SCHEMA_VERSION};\n"
            )

            # database_session commits the
            # transaction when the block exits.

    report = inspect_database(db_path)

    report["initialization_status"] = (
        "existing_database_validated"
        if existing_version == SCHEMA_VERSION
        else "database_initialized"
    )

    report["database_existed_before"] = (
        database_existed
    )

    report["initialization_ms"] = (
        time.perf_counter() - start
    ) * 1000

    if not report["validation_passed"]:

        raise RuntimeError(
            "Database validation failed."
        )

    return report


# ==========================================
# 3. MAIN EXECUTION
# ==========================================

def main():

    logging.basicConfig(
        level=logging.INFO
    )

    try:

        report = initialize_database()

        print("\n" + "=" * 70)

        print("DATABASE INITIALIZATION REPORT")

        print("=" * 70)

        print(
            json.dumps(
                report,
                indent=4
            )
        )

    except Exception as error:

        logger.error(
            "Database initialization failed: %s",
            type(error).__name__
        )

        raise


if __name__ == "__main__":

    main()
