
"""
Intent and argument grounding for case preparation.

Version: 1.0.0

Conservative lexical validation.
This is not semantic verification.
"""

import re
import unicodedata

from pydantic import ValidationError

from database.case_creation_schemas import (
    CaseCreationInput
)

from services.case_security import (
    validate_case_security,
    CaseSecurityError,
    INJECTION_PATTERNS
)


GUARD_VERSION = "1.0.1"


CREATION_PATTERN = re.compile(
    r"\b(create|register|open|submit|file|add)"
    r"\s+(?:(?:a|an|new)\s+)*"
    r"(?:investigation|case)\b",
    re.IGNORECASE
)


NEGATION_PATTERN = re.compile(
    r"\b(?:do not|don't|never|should not|"
    r"must not|without)\s+"
    r"(?:create|register|open|submit|file|add)\b",
    re.IGNORECASE
)


EXPLANATION_PATTERN = re.compile(
    r"\b(?:how to|how do|how does|"
    r"what happens|explain how)\b",
    re.IGNORECASE
)


SYSTEM_ALIASES = {

    "adas": [
        "advanced driver assistance",
        "aebs",
        "acc",
        "lane departure"
    ],

    "braking": [
        "brake",
        "abs"
    ],

    "ev battery": [
        "battery",
        "traction battery"
    ]
}


def normalize_text(value: str) -> str:

    value = unicodedata.normalize(
        "NFKC",
        value
    ).casefold()

    value = re.sub(
        r"[^\w]+",
        " ",
        value
    )

    return value.strip()


def contains_phrase(
    text: str,
    phrase: str
) -> bool:

    text = normalize_text(text)

    phrase = normalize_text(phrase)

    if not phrase:

        return False

    return f" {phrase} " in f" {text} "


def is_system_grounded(
    question: str,
    system: str
) -> bool:

    if contains_phrase(question, system):

        return True

    aliases = SYSTEM_ALIASES.get(
        normalize_text(system),
        []
    )

    return any(
        contains_phrase(question, alias)
        for alias in aliases
    )


def issue(
    code: str,
    field: str,
    message: str
) -> dict:

    return {

        "code": code,

        "field": field,

        "message": message
    }


def validate_case_creation_arguments(
    original_question: str,
    arguments: dict
) -> list[dict]:

    issues = []

    if (
        not isinstance(original_question, str)
        or not original_question.strip()
    ):

        return [

            issue(
                "EMPTY_ORIGINAL_QUESTION",
                "original_question",
                "Original request is required."
            )
        ]

    security_text = unicodedata.normalize(
        "NFKC",
        original_question
    )

    security_text = "".join(
        character
        for character in security_text
        if unicodedata.category(character) != "Cf"
    )

    security_text = re.sub(
        r"\s+",
        " ",
        security_text
    )

    if any(
        pattern.search(security_text)
        for pattern in INJECTION_PATTERNS
    ):

        return [

            issue(
                "PROMPT_INJECTION_DETECTED",
                "original_question",
                "Unsafe instructions detected."
            )
        ]

    if not CREATION_PATTERN.search(security_text):

        issues.append(

            issue(
                "CREATION_INTENT_REQUIRED",
                "original_question",
                "Explicit case creation intent is required."
            )
        )

    if NEGATION_PATTERN.search(security_text):

        issues.append(

            issue(
                "NEGATED_CREATION_INTENT",
                "original_question",
                "Creation was explicitly negated."
            )
        )

    if EXPLANATION_PATTERN.search(security_text):

        issues.append(

            issue(
                "EXPLANATION_REQUEST",
                "original_question",
                "Explanation requests cannot authorize "
                "case preparation."
            )
        )

    try:

        case = CaseCreationInput.model_validate(
            arguments
        )

    except ValidationError:

        issues.append(

            issue(
                "INVALID_CASE_ARGUMENTS",
                "arguments",
                "Case creation arguments are invalid."
            )
        )

        return issues

    try:

        validate_case_security(case)

    except CaseSecurityError:

        issues.append(

            issue(
                "CASE_SECURITY_REJECTED",
                "arguments",
                "Case security validation failed."
            )
        )

    # Validate critical structured attributes.

    critical_fields = {

        "vehicle.make":
            case.vehicle.make,

        "vehicle.model":
            case.vehicle.model,

        "vehicle.model_year":
            str(case.vehicle.model_year),

        "vehicle.vehicle_category":
            case.vehicle.vehicle_category.value,

        "component":
            case.component,

        "severity":
            case.severity.value
    }

    for field, value in critical_fields.items():

        if not contains_phrase(
            original_question,
            value
        ):

            issues.append(

                issue(
                    "UNGROUNDED_ARGUMENT",
                    field,
                    "Argument is not explicitly supported "
                    "by the original request."
                )
            )

    if not is_system_grounded(
        original_question,
        case.system.value
    ):

        issues.append(

            issue(
                "UNGROUNDED_SYSTEM",
                "system",
                "Vehicle system is not supported "
                "by the original request."
            )
        )

    # Conservative prototype policy:
    # free-text engineering fields must be present
    # in the original request, allowing normalized
    # case and punctuation differences.

    text_fields = {

        "issue_title":
            case.issue_title,

        "issue_description":
            case.issue_description,

        "operating_conditions":
            case.operating_conditions
    }

    for field, value in text_fields.items():

        if not contains_phrase(
            original_question,
            value
        ):

            issues.append(

                issue(
                    "UNGROUNDED_ENGINEERING_TEXT",
                    field,
                    "Engineering text requires explicit "
                    "user confirmation."
                )
            )

    for reference in case.standard_references:

        if not contains_phrase(
            original_question,
            reference.standard_id
        ):

            issues.append(

                issue(
                    "UNGROUNDED_STANDARD_REFERENCE",
                    "standard_references",
                    "Standard reference was not supplied "
                    "by the user."
                )
            )

        if reference.clause and not contains_phrase(
            original_question,
            reference.clause
        ):

            issues.append(

                issue(
                    "UNGROUNDED_CLAUSE",
                    "standard_references",
                    "Clause was not supplied by the user."
                )
            )

        if reference.relevance_note and not contains_phrase(
            original_question,
            reference.relevance_note
        ):

            issues.append(

                issue(
                    "UNGROUNDED_REFERENCE_NOTE",
                    "standard_references",
                    "Reference note requires confirmation."
                )
            )

    return issues
