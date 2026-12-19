
"""
Controlled read-only SQL repository for
automotive investigation retrieval.

No LLM-generated SQL is executed.
"""

from pathlib import Path
from time import perf_counter

from database.db_config import (
    DATABASE_PATH,
    database_session
)

from database.repository_schemas import (
    IssueSearchInput,
    IssueSearchResponse,
    InvestigationResult,
    VehicleResult,
    SystemResult,
    StandardReferenceResult
)


REPOSITORY_VERSION = "1.0.0"


DISCLAIMER = (
    "Synthetic investigations contain fictional "
    "engineering findings. User-reported cases "
    "may contain unverified information. "
    "Historical findings and candidate standard "
    "references do not establish the root cause "
    "or regulatory compliance of a new issue."
)


# ==========================================
# 1. APPROVED SQL TEMPLATES
# ==========================================

BASE_FROM = """
FROM investigation_cases c
JOIN vehicles v
    ON c.vehicle_id = v.vehicle_id
JOIN vehicle_systems s
    ON c.system_id = s.system_id
"""


BASE_SELECT = """
SELECT
    c.case_id,

    v.vehicle_id,
    v.make,
    v.model,
    v.model_year,
    v.vehicle_category,

    s.system_id,
    s.system_name,
    s.component,

    c.issue_title,
    c.issue_description,
    c.operating_conditions,
    c.severity,
    c.root_cause,
    c.root_cause_status,
    c.corrective_action,
    c.status,
    c.source_type,
    c.created_at,
    c.updated_at
"""


SORT_OPTIONS = {

    "severity": """
        CASE c.severity
            WHEN 'critical' THEN 1
            WHEN 'high' THEN 2
            WHEN 'medium' THEN 3
            WHEN 'low' THEN 4
            ELSE 5
        END ASC,
        c.case_id ASC
    """,

    "case_id": "c.case_id ASC",

    "created_at": (
        "c.created_at DESC, c.case_id ASC"
    )
}


# ==========================================
# 2. KEYWORD ESCAPING
# ==========================================

def escape_like(value: str) -> str:

    return (
        value
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


# ==========================================
# 3. BUILD APPROVED SEARCH CONDITIONS
# ==========================================

def build_search_conditions(
    request: IssueSearchInput
) -> tuple[str, list]:

    conditions = []

    parameters = []

    # Fixed mapping of approved fields
    # to database columns.

    exact_filters = [

        ("case_id", "c.case_id"),

        ("make", "v.make"),

        ("model", "v.model"),

        ("model_year", "v.model_year"),

        (
            "vehicle_category",
            "v.vehicle_category"
        ),

        ("system", "s.system_name"),

        ("component", "s.component"),

        ("severity", "c.severity"),

        ("status", "c.status"),

        (
            "root_cause_status",
            "c.root_cause_status"
        ),

        ("source_type", "c.source_type")
    ]

    for field, column in exact_filters:

        value = getattr(request, field)

        if value is None:
            continue

        # Convert enum to database value.

        if hasattr(value, "value"):
            value = value.value

        if isinstance(value, str):

            conditions.append(
                f"{column} = ? COLLATE NOCASE"
            )

        else:

            conditions.append(
                f"{column} = ?"
            )

        parameters.append(value)

    # --------------------------------------
    # Keyword search
    # --------------------------------------

    if request.keyword:

        keyword = (
            "%"
            + escape_like(request.keyword)
            + "%"
        )

        searchable_columns = [

            "c.issue_title",

            "c.issue_description",

            "c.operating_conditions",

            "c.root_cause",

            "c.corrective_action",

            "s.system_name",

            "s.component"
        ]

        keyword_conditions = []

        for column in searchable_columns:

            keyword_conditions.append(
                f"{column} LIKE ? ESCAPE '\\'"
            )

            parameters.append(keyword)

        conditions.append(
            "("
            + " OR ".join(keyword_conditions)
            + ")"
        )

    # --------------------------------------
    # Standard reference filter
    # --------------------------------------

    if request.standard_id:

        conditions.append(
            """
            EXISTS (
                SELECT 1
                FROM case_standard_references r
                WHERE r.case_id = c.case_id
                AND r.standard_id = ?
                    COLLATE NOCASE
            )
            """
        )

        parameters.append(
            request.standard_id
        )

    # --------------------------------------
    # Unresolved investigation filter
    # --------------------------------------

    if request.unresolved_only:

        conditions.append(
            "c.status IN (?, ?)"
        )

        parameters.extend([
            "open",
            "investigating"
        ])

    where_clause = ""

    if conditions:

        where_clause = (
            " WHERE "
            + " AND ".join(conditions)
        )

    return where_clause, parameters


# ==========================================
# 4. REPOSITORY CLASS
# ==========================================

class AutomotiveIssueRepository:

    def __init__(
        self,
        db_path: Path = DATABASE_PATH
    ):

        self.db_path = Path(
            db_path
        ).resolve()

        if not self.db_path.is_file():

            raise FileNotFoundError(
                f"Database not found: {self.db_path}"
            )

    # --------------------------------------
    # Load references for all returned cases
    # --------------------------------------

    def _load_standard_references(
        self,
        connection,
        case_ids: list[str]
    ) -> dict:

        references = {
            case_id: []
            for case_id in case_ids
        }

        if not case_ids:
            return references

        placeholders = ",".join(
            "?" for _ in case_ids
        )

        rows = connection.execute(
            f"""
            SELECT
                case_id,
                standard_id,
                clause,
                relevance_note,
                verification_status
            FROM case_standard_references
            WHERE case_id IN ({placeholders})
            ORDER BY
                case_id,
                standard_id,
                clause
            """,
            case_ids
        ).fetchall()

        for row in rows:

            reference = StandardReferenceResult(

                standard_id=row["standard_id"],

                clause=row["clause"],

                relevance_note=row[
                    "relevance_note"
                ],

                verification_status=row[
                    "verification_status"
                ]
            )

            references[
                row["case_id"]
            ].append(reference)

        return references

    # --------------------------------------
    # Convert SQLite row into structured result
    # --------------------------------------

    def _build_result(
        self,
        row,
        references
    ) -> InvestigationResult:

        return InvestigationResult(

            case_id=row["case_id"],

            vehicle=VehicleResult(

                vehicle_id=row["vehicle_id"],

                make=row["make"],

                model=row["model"],

                model_year=row["model_year"],

                vehicle_category=row[
                    "vehicle_category"
                ]
            ),

            system=SystemResult(

                system_id=row["system_id"],

                system_name=row["system_name"],

                component=row["component"]
            ),

            issue_title=row["issue_title"],

            issue_description=row[
                "issue_description"
            ],

            operating_conditions=row[
                "operating_conditions"
            ],

            severity=row["severity"],

            root_cause=row["root_cause"],

            root_cause_status=row[
                "root_cause_status"
            ],

            corrective_action=row[
                "corrective_action"
            ],

            status=row["status"],

            source_type=row["source_type"],

            created_at=row["created_at"],

            updated_at=row["updated_at"],

            standard_references=references
        )

    # --------------------------------------
    # Main structured search
    # --------------------------------------

    def search(
        self,
        request: IssueSearchInput | dict
    ) -> dict:

        start_time = perf_counter()

        if isinstance(
            request,
            IssueSearchInput
        ):

            request = IssueSearchInput.model_validate(
                request.model_dump(mode="json")
            )

        else:

            request = (
                IssueSearchInput.model_validate(
                    request
                )
            )

        where_clause, parameters = (
            build_search_conditions(request)
        )

        order_by = SORT_OPTIONS[
            request.sort_by
        ]

        count_sql = (
            "SELECT COUNT(*) "
            + BASE_FROM
            + where_clause
        )

        search_sql = (
            BASE_SELECT
            + BASE_FROM
            + where_clause
            + " ORDER BY "
            + order_by
            + " LIMIT ? OFFSET ?"
        )

        search_parameters = (
            parameters
            + [request.limit, request.offset]
        )

        # Read-only database access.

        with database_session(
            self.db_path,
            read_only=True
        ) as connection:

            # Keep count and results within
            # the same database snapshot.

            connection.execute("BEGIN")

            total_matches = connection.execute(
                count_sql,
                parameters
            ).fetchone()[0]

            rows = connection.execute(
                search_sql,
                search_parameters
            ).fetchall()

            case_ids = [
                row["case_id"]
                for row in rows
            ]

            references = (
                self._load_standard_references(
                    connection,
                    case_ids
                )
            )

            results = [

                self._build_result(
                    row,
                    references[row["case_id"]]
                )

                for row in rows
            ]

        elapsed_ms = (
            perf_counter() - start_time
        ) * 1000

        response = IssueSearchResponse(

            repository_version=REPOSITORY_VERSION,

            status=(
                "success"
                if results
                else "no_results"
            ),

            filters=request.model_dump(
                mode="json",
                exclude_none=True
            ),

            total_matches=total_matches,

            result_count=len(results),

            limit=request.limit,

            offset=request.offset,

            has_more=(
                request.offset + len(results)
                < total_matches
            ),

            latency_ms=round(elapsed_ms, 3),

            results=results,

            disclaimer=DISCLAIMER
        )

        return response.model_dump(
            mode="json"
        )

    # --------------------------------------
    # Exact case lookup
    # --------------------------------------

    def get_case(
        self,
        case_id: str
    ) -> dict | None:

        response = self.search(

            IssueSearchInput(
                case_id=case_id,
                limit=1
            )
        )

        if not response["results"]:

            return None

        return response["results"][0]

    # --------------------------------------
    # Count matching investigations
    # --------------------------------------

    def count_cases(
        self,
        request: IssueSearchInput | dict | None = None
    ) -> int:

        if request is None:

            request = IssueSearchInput()

        elif isinstance(
            request,
            IssueSearchInput
        ):

            request = IssueSearchInput.model_validate(
                request.model_dump(mode="json")
            )

        else:

            request = (
                IssueSearchInput.model_validate(
                    request
                )
            )

        where_clause, parameters = (
            build_search_conditions(request)
        )

        with database_session(
            self.db_path,
            read_only=True
        ) as connection:

            return connection.execute(
                "SELECT COUNT(*) "
                + BASE_FROM
                + where_clause,
                parameters
            ).fetchone()[0]
