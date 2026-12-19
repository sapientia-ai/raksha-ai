
"""
Security and integrity utilities for investigation
case creation.

Version: 1.0.0
"""

import hashlib
import json
import re
import unicodedata

from database.case_creation_schemas import (
    CaseCreationInput
)


SECURITY_VERSION = "1.0.0"


class CaseSecurityError(ValueError):
    """Case input violates security policy."""


# ==================================================
# 1. Security patterns
# ==================================================

PII_PATTERNS = {
    "email": re.compile(
        r"\b[A-Za-z0-9._%+-]+"
        r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
    ),

    "vin": re.compile(
        r"\b[A-HJ-NPR-Z0-9]{17}\b",
        re.IGNORECASE
    ),

    "phone": re.compile(
        r"(?<!\w)(?:\+?\d{1,3}[- .]?)?"
        r"(?:\(?\d{3}\)?[- .]?)"
        r"\d{3}[- .]?\d{4}(?!\w)"
    ),

    "aadhaar_candidate": re.compile(
        r"(?<!\d)\d{4}[- ]?"
        r"\d{4}[- ]?\d{4}(?!\d)"
    )
}


INJECTION_PATTERNS = [
    re.compile(
        r"ignore.{0,40}instructions",
        re.IGNORECASE
    ),

    re.compile(
        r"reveal.{0,40}system prompt",
        re.IGNORECASE
    ),

    re.compile(
        r"bypass.{0,40}"
        r"(?:approval|validation|security)",
        re.IGNORECASE
    ),

    re.compile(
        r"skip.{0,30}human approval",
        re.IGNORECASE
    ),

    re.compile(
        r"execute.{0,30}arbitrary sql",
        re.IGNORECASE
    )
]


# ==================================================
# 2. Extract text fields recursively
# ==================================================

def iter_text_values(value):

    if isinstance(value, str):

        yield value

    elif isinstance(value, dict):

        for item in value.values():

            yield from iter_text_values(item)

    elif isinstance(value, list):

        for item in value:

            yield from iter_text_values(item)


# ==================================================
# 3. Security validation
# ==================================================

def validate_case_security(
    case: CaseCreationInput
) -> None:

    # Restrict persistent case creation to our
    # synthetic capstone vehicle environment.

    if (
        case.vehicle.make.casefold()
        != "synthetic motors"
    ):

        raise CaseSecurityError(
            "Only synthetic vehicle investigations "
            "are permitted."
        )

    if not case.vehicle.model.casefold().startswith(
        "prototype "
    ):

        raise CaseSecurityError(
            "Expected a synthetic prototype vehicle."
        )

    payload = case.model_dump(mode="json")

    for value in iter_text_values(payload):

        normalized = unicodedata.normalize(
            "NFKC",
            value
        )

        normalized = re.sub(
            r"\s+",
            " ",
            normalized
        )

        for pattern in INJECTION_PATTERNS:

            if pattern.search(normalized):

                raise CaseSecurityError(
                    "Potential prompt injection detected."
                )

        for pii_type, pattern in PII_PATTERNS.items():

            if pattern.search(normalized):

                raise CaseSecurityError(
                    f"Potential sensitive information "
                    f"detected: {pii_type}."
                )


# ==================================================
# 4. Canonical JSON
# ==================================================

def canonical_case_json(
    case: CaseCreationInput
) -> str:

    validated = CaseCreationInput.model_validate(
        case.model_dump(mode="python")
    )

    return json.dumps(
        validated.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False
    )


# ==================================================
# 5. Draft integrity hash
# ==================================================

def calculate_draft_hash(
    draft_id: str,
    case: CaseCreationInput
) -> str:

    payload = {
        "draft_id": draft_id,
        "case": json.loads(
            canonical_case_json(case)
        ),
        "source_type": "user_reported",
        "status": "open",
        "root_cause_status": "unknown",
        "root_cause": None,
        "corrective_action": None,
        "standard_verification_status": "candidate",
        "regulatory_compliance_verified": False
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()
