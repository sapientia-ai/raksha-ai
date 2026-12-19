
"""
Database configuration and connection management.

Project:
    Automotive Engineering Issue Investigation Agent
"""

import sqlite3

from pathlib import Path
from contextlib import contextmanager


# ==========================================
# 1. DATABASE CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(
    __file__
).resolve().parents[1]

DATABASE_DIR = (
    PROJECT_ROOT / "data" / "database"
)

DATABASE_PATH = (
    DATABASE_DIR / "investigations.db"
)

SCHEMA_PATH = (
    Path(__file__).resolve().parent / "schema.sql"
)

SCHEMA_VERSION = 1

DATABASE_TIMEOUT = 10


# ==========================================
# 2. DATABASE CONNECTION
# ==========================================

def get_connection(
    db_path: Path = DATABASE_PATH,
    read_only: bool = False
) -> sqlite3.Connection:

    db_path = Path(db_path).resolve()

    if read_only:

        # Read-only connection cannot create
        # or modify the database.

        if not db_path.is_file():

            raise FileNotFoundError(
                "Investigation database does not exist."
            )

        connection = sqlite3.connect(
            db_path.as_uri() + "?mode=ro",
            uri=True,
            timeout=DATABASE_TIMEOUT
        )

    else:

        db_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        connection = sqlite3.connect(
            str(db_path),
            timeout=DATABASE_TIMEOUT
        )

    try:

        # Return rows with named columns.
        connection.row_factory = sqlite3.Row

        # SQLite requires foreign keys to be
        # enabled for each connection.
        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        connection.execute(
            "PRAGMA busy_timeout = 10000"
        )

        if read_only:

            connection.execute(
                "PRAGMA query_only = ON"
            )

        return connection

    except Exception:

        connection.close()

        raise


# ==========================================
# 3. TRANSACTION MANAGEMENT
# ==========================================

@contextmanager
def database_session(
    db_path: Path = DATABASE_PATH,
    read_only: bool = False
):

    connection = get_connection(
        db_path=db_path,
        read_only=read_only
    )

    try:

        yield connection

        if not read_only:

            connection.commit()

    except Exception:

        connection.rollback()

        raise

    finally:

        connection.close()
