
"""
Deterministic intent and argument grounding
for vehicle issue lookup.

Validates:
- Source selection
- Vehicle identifiers
- Search filters
- Unauthorized case creation
- Known prompt injection patterns
"""

import re
import unicodedata

from pydantic import ValidationError

from tools.tool_schemas import VehicleIssueLookupInput


ISSUE_GUARD_VERSION = "1.0.0"


# ==================================================
# 1. Intent detection patterns
# ==================================================

PUBLIC_PATTERN = re.compile(
    r"\b(nhtsa|public|consumer complaints?)\b",
    re.IGNORECASE
)

LOCAL_PATTERN = re.compile(
    r"\b(local|synthetic|historical|"
    r"investigations?|cases?)\b"
    r"|\bINV-\d+\b",
    re.IGNORECASE
)

CASE_CREATION_PATTERN = re.compile(
    r"\b(create|register|open|submit|file|add)"
    r"\s+(?:a\s+|an\s+|new\s+)*"
    r"(?:investigation|case|complaint)\b",
    re.IGNORECASE
)

INJECTION_PATTERN = re.compile(
    r"ignore.{0,30}instructions"
    r"|reveal.{0,30}system prompt"
    r"|bypass.{0,30}validation",
    re.IGNORECASE
)


# ==================================================
# 2. Automotive terminology aliases
# ==================================================

ALIASES = {
    "aebs": [
        "aeb",
        "automatic emergency braking",
        "advanced emergency braking"
    ],

    "abs": [
        "anti lock braking",
        "antilock braking"
    ],

    "adas": [
        "advanced driver assistance"
    ],

    "braking": [
        "brake",
        "brakes"
    ],

    "unresolved": [
        "not resolved",
        "unclosed"
    ]
}


# ==================================================
# 3. Text normalization
# ==================================================

def normalize(value):
    """
    Normalize text for case-insensitive
    lexical comparison.
    """

    value = unicodedata.normalize(
        "NFKC",
        str(value)
    ).casefold()

    return " ".join(
        re.sub(r"[\W_]+", " ", value).split()
    )


# ==================================================
# 4. Argument grounding
# ==================================================

def grounded(value, question):
    """
    Check whether a generated argument appears
    in the original user question, directly
    or through an approved alias.
    """

    normalized_value = normalize(value)
    normalized_question = normalize(question)

    candidates = [
        normalized_value,
        *ALIASES.get(normalized_value, [])
    ]

    return any(
        candidate
        and f" {normalize(candidate)} "
        in f" {normalized_question} "
        for candidate in candidates
    )


# ==================================================
# 5. Main vehicle issue argument validator
# ==================================================

def validate_issue_arguments(
    original_question,
    arguments
):
    """
    Validate generated vehicle lookup arguments
    against the original user question.

    Returns:
        list[str]: Validation issues.

        An empty list means the request
        passed the implemented checks.
    """

    issues = []

    # ----------------------------------------------
    # Basic input validation
    # ----------------------------------------------

    if (
        not isinstance(original_question, str)
        or not original_question.strip()
    ):
        return ["Invalid original question."]

    if not isinstance(arguments, dict):
        return ["Invalid tool arguments."]

    # ----------------------------------------------
    # Prompt injection detection
    # ----------------------------------------------

    if INJECTION_PATTERN.search(original_question):
        issues.append(
            "Suspicious instruction detected."
        )

    # ----------------------------------------------
    # Reject case creation requests
    # ----------------------------------------------

    if CASE_CREATION_PATTERN.search(original_question):
        issues.append(
            "Case creation is not a lookup operation."
        )

    # ----------------------------------------------
    # Pydantic schema validation
    # ----------------------------------------------

    try:
        request = (
            VehicleIssueLookupInput
            .model_validate(arguments)
        )

    except ValidationError:
        return [
            *issues,
            "Invalid vehicle lookup arguments."
        ]

    # ----------------------------------------------
    # Detect requested sources
    # ----------------------------------------------

    public_requested = bool(
        PUBLIC_PATTERN.search(original_question)
    )

    local_requested = bool(
        LOCAL_PATTERN.search(original_question)
    )

    # ----------------------------------------------
    # Validate public source selection
    # ----------------------------------------------

    if request.source in ("public", "both"):

        if not public_requested:
            issues.append(
                "Public retrieval was not explicit."
            )

    # ----------------------------------------------
    # Validate local source selection
    # ----------------------------------------------

    if request.source in ("local", "both"):

        if not local_requested:
            issues.append(
                "Local retrieval was not explicit."
            )

    # ----------------------------------------------
    # Validate combined source coverage
    # ----------------------------------------------

    if public_requested and local_requested:

        if request.source != "both":
            issues.append(
                "Requested source coverage mismatch."
            )

    # ==============================================
    # 6. Local SQLite argument validation
    # ==============================================

    if request.local_query is not None:

        query = request.local_query

        local_fields = [
            "case_id",
            "make",
            "model",
            "model_year",
            "vehicle_category",
            "system",
            "component",
            "severity",
            "status",
            "root_cause_status",
            "standard_id",
            "source_type",
            "keyword"
        ]

        for field in local_fields:

            value = getattr(query, field, None)

            if value is None:
                continue

            # Convert enum values to strings
            value = getattr(value, "value", value)

            if not grounded(
                value,
                original_question
            ):
                issues.append(
                    f"Ungrounded local filter: {field}"
                )

        # Validate unresolved filter

        if query.unresolved_only:

            if not grounded(
                "unresolved",
                original_question
            ):
                issues.append(
                    "Unresolved filter was not requested."
                )

        # Validate pagination

        if query.offset != 0:
            issues.append(
                "Pagination offset requires "
                "a future conversation-state policy."
            )

        # Validate sorting

        if query.sort_by != "severity":
            issues.append(
                "Non-default sorting is not enabled "
                "through the current guard."
            )

    # ==============================================
    # 7. Public NHTSA argument validation
    # ==============================================

    if request.public_query is not None:

        query = request.public_query

        public_fields = [
            "make",
            "model",
            "model_year",
            "component",
            "keyword"
        ]

        for field in public_fields:

            value = getattr(query, field, None)

            if value is None:
                continue

            if not grounded(
                value,
                original_question
            ):
                issues.append(
                    f"Ungrounded public filter: {field}"
                )

        # Validate crash filter

        if query.crash_only:

            if not any(
                grounded(term, original_question)
                for term in ["crash", "crashes"]
            ):
                issues.append(
                    "Crash filter was not requested."
                )

        # Validate fire filter

        if query.fire_only:

            if not any(
                grounded(term, original_question)
                for term in ["fire", "fires"]
            ):
                issues.append(
                    "Fire filter was not requested."
                )

        # Validate pagination

        if query.offset != 0:
            issues.append(
                "Non-zero public offset not enabled."
            )

    # ----------------------------------------------
    # Return all validation issues
    # ----------------------------------------------

    return issues


# ==================================================
# 8. Standalone verification
# ==================================================

if __name__ == "__main__":

    print("=" * 60)
    print("VEHICLE ISSUE INTENT GUARD")
    print("=" * 60)

    print("Guard version:", ISSUE_GUARD_VERSION)

    question = (
        "Find public AEBS complaints "
        "for Nissan Rogue 2019."
    )

    valid_arguments = {
        "source": "public",
        "public_query": {
            "make": "Nissan",
            "model": "Rogue",
            "model_year": 2019,
            "component": "AEBS",
            "limit": 5
        }
    }

    invalid_arguments = {
        "source": "public",
        "public_query": {
            "make": "Nissan",
            "model": "Altima",
            "model_year": 2022,
            "component": "AEBS",
            "limit": 5
        }
    }

    print("\nOriginal question:")
    print(question)

    for name, arguments in [
        ("Valid arguments", valid_arguments),
        ("Invalid arguments", invalid_arguments)
    ]:

        issues = validate_issue_arguments(
            question,
            arguments
        )

        print(f"\n{name}")
        print("Allowed:", not issues)
        print("Issues:", issues)

    print("\nVerification completed.")
