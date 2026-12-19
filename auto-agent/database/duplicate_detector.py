
"""
Duplicate detection for automotive investigations.

Version: 1.0.0

Read-only operation by default.
Supports an existing database transaction for
future atomic duplicate rechecking.
"""

import math
import sqlite3
import time

from database.db_config import get_connection

from database.case_creation_schemas import (
    CaseCreationInput,
    DuplicateCandidate,
    DuplicateMatchType
)

from database.text_similarity import (
    exact_text_match,
    text_similarity
)


# ==================================================
# 1. Configuration
# ==================================================

DETECTOR_VERSION = "1.0.0"

DEFAULT_THRESHOLD = 0.80

TITLE_WEIGHT = 0.50
DESCRIPTION_WEIGHT = 0.35
CONDITIONS_WEIGHT = 0.15

MAX_RETURNED_CANDIDATES = 10


# ==================================================
# 2. Duplicate detection exception
# ==================================================

class DuplicateDetectionError(RuntimeError):
    """Controlled duplicate detection failure."""


# ==================================================
# 3. Duplicate detector
# ==================================================

class AutomotiveDuplicateDetector:

    def __init__(
        self,
        threshold: float = DEFAULT_THRESHOLD
    ):

        if (
            isinstance(threshold, bool)
            or not isinstance(
                threshold,
                (int, float)
            )
            or not math.isfinite(threshold)
            or not 0.0 <= threshold <= 1.0
        ):

            raise ValueError(
                "Threshold must be between 0 and 1."
            )

        self.threshold = float(threshold)

    # ----------------------------------------------
    # Retrieve matching vehicle/system candidates
    # ----------------------------------------------

    def _fetch_candidates(
        self,
        connection: sqlite3.Connection,
        case: CaseCreationInput
    ):

        query = """
            SELECT
                c.case_id,
                c.issue_title,
                c.issue_description,
                c.operating_conditions,
                c.status,
                c.source_type

            FROM investigation_cases AS c

            INNER JOIN vehicles AS v
                ON c.vehicle_id = v.vehicle_id

            INNER JOIN vehicle_systems AS s
                ON c.system_id = s.system_id

            WHERE
                v.make COLLATE NOCASE = ?
                AND v.model COLLATE NOCASE = ?
                AND v.model_year = ?
                AND v.vehicle_category = ?
                AND s.system_name COLLATE NOCASE = ?
                AND s.component COLLATE NOCASE = ?

            ORDER BY c.case_id
        """

        parameters = (
            case.vehicle.make,
            case.vehicle.model,
            case.vehicle.model_year,
            case.vehicle.vehicle_category.value,
            case.system.value,
            case.component
        )

        cursor = connection.execute(
            query,
            parameters
        )

        # Convert rows to dictionaries independently
        # of the connection's row_factory setting.

        column_names = [
            column[0]
            for column in cursor.description
        ]

        return [
            dict(zip(column_names, row))
            for row in cursor.fetchall()
        ]

    # ----------------------------------------------
    # Score a candidate
    # ----------------------------------------------

    def _score_candidate(
        self,
        case: CaseCreationInput,
        candidate: dict
    ) -> dict:

        title_score = text_similarity(
            case.issue_title,
            candidate["issue_title"]
        )

        description_score = text_similarity(
            case.issue_description,
            candidate["issue_description"]
        )

        conditions_score = text_similarity(
            case.operating_conditions,
            candidate["operating_conditions"]
        )

        weighted_score = (
            TITLE_WEIGHT * title_score
            + DESCRIPTION_WEIGHT * description_score
            + CONDITIONS_WEIGHT * conditions_score
        )

        exact_title = exact_text_match(
            case.issue_title,
            candidate["issue_title"]
        )

        exact_description = exact_text_match(
            case.issue_description,
            candidate["issue_description"]
        )

        if exact_title:

            match_type = (
                DuplicateMatchType.EXACT_TITLE
            )

        elif exact_description:

            match_type = (
                DuplicateMatchType.EXACT_DESCRIPTION
            )

        else:

            match_type = (
                DuplicateMatchType.SIMILAR_TEXT
            )

        is_duplicate = (
            exact_title
            or exact_description
            or weighted_score >= self.threshold
        )

        return {
            "case_id": candidate["case_id"],

            "issue_title":
                candidate["issue_title"],

            "source_type":
                candidate["source_type"],

            "case_status":
                candidate["status"],

            "title_similarity":
                round(title_score, 6),

            "description_similarity":
                round(description_score, 6),

            "conditions_similarity":
                round(conditions_score, 6),

            "weighted_similarity":
                round(weighted_score, 6),

            "exact_title_match":
                exact_title,

            "exact_description_match":
                exact_description,

            "match_type":
                match_type.value,

            "potential_duplicate":
                is_duplicate
        }

    # ----------------------------------------------
    # Execute detection
    # ----------------------------------------------

    def detect(
        self,
        case: CaseCreationInput,
        connection: sqlite3.Connection | None = None
    ) -> dict:

        start = time.perf_counter()

        if not isinstance(
            case,
            CaseCreationInput
        ):

            raise TypeError(
                "Expected CaseCreationInput."
            )

        # Revalidate in case a mutable Pydantic model
        # was changed after initial validation.

        case = CaseCreationInput.model_validate(
            case.model_dump(mode="python")
        )

        owns_connection = connection is None

        try:

            if owns_connection:

                connection = get_connection(
                    read_only=True
                )

            candidates = self._fetch_candidates(
                connection,
                case
            )

            scored_candidates = [
                self._score_candidate(
                    case,
                    candidate
                )
                for candidate in candidates
            ]

            matches = [
                item
                for item in scored_candidates
                if item["potential_duplicate"]
            ]

            # Prioritize exact matches, then score.
            matches.sort(
                key=lambda item: (
                    not (
                        item["exact_title_match"]
                        or item["exact_description_match"]
                    ),
                    -item["weighted_similarity"],
                    item["case_id"]
                )
            )

            returned_matches = matches[
                :MAX_RETURNED_CANDIDATES
            ]

            duplicate_cases = []

            for item in returned_matches:

                # Avoid exposing stored user-reported
                # narratives through this response.

                safe_title = (
                    item["issue_title"]
                    if item["source_type"] == "synthetic"
                    else "User-reported investigation"
                )

                duplicate = DuplicateCandidate(
                    case_id=item["case_id"],
                    issue_title=safe_title,
                    similarity_score=(
                        item["weighted_similarity"]
                    ),
                    match_type=item["match_type"]
                )

                duplicate_cases.append(
                    duplicate.model_dump(
                        mode="json"
                    )
                )

            return {
                "detector_version":
                    DETECTOR_VERSION,

                "status":
                    "duplicate_detected"
                    if matches
                    else "no_duplicate",

                "duplicate_found":
                    bool(matches),

                "threshold":
                    self.threshold,

                "candidate_count":
                    len(candidates),

                "duplicate_count":
                    len(matches),

                "returned_duplicate_count":
                    len(duplicate_cases),

                "duplicate_cases":
                    duplicate_cases,

                "scoring_weights": {
                    "title": TITLE_WEIGHT,
                    "description": DESCRIPTION_WEIGHT,
                    "operating_conditions":
                        CONDITIONS_WEIGHT
                },

                "latency_ms":
                    round(
                        (
                            time.perf_counter()
                            - start
                        ) * 1000,
                        3
                    ),

                "limitations": [
                    "Similarity scores are heuristic.",
                    "Only matching vehicle and component "
                    "configurations are compared.",
                    "Potential duplicates require "
                    "engineering review."
                ]
            }

        except sqlite3.Error as exc:

            # Fail closed: a database failure must not
            # be interpreted as no duplicate found.

            raise DuplicateDetectionError(
                "Unable to complete duplicate detection."
            ) from exc

        finally:

            if (
                owns_connection
                and connection is not None
            ):

                connection.close()
