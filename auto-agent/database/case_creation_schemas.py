
"""
Structured schemas for automotive investigation
case creation.

Automotive Engineering Issue Investigation Agent.

Version: 1.0.0

This module defines data contracts only.
It does not perform database writes.
"""

import re
import unicodedata

from enum import Enum
from datetime import date
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)

from database.seed_schemas import VehicleSystem


# ==================================================
# 1. Configuration
# ==================================================

SCHEMA_VERSION = "1.0.0"

AIS_PATTERN = re.compile(
    r"^AIS-\d{3,4}$"
)

CASE_ID_PATTERN = r"^INV-\d{3,}$"

CONTROL_CHARACTER_PATTERN = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]"
)


# ==================================================
# 2. Common schema
# ==================================================

class StrictSchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )


# ==================================================
# 3. Enumerations
# ==================================================

class Severity(str, Enum):

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class VehicleCategory(str, Enum):

    M1 = "M1"
    M2 = "M2"
    M3 = "M3"
    N1 = "N1"
    N2 = "N2"
    N3 = "N3"


class CreationStatus(str, Enum):

    APPROVAL_REQUIRED = "approval_required"

    DUPLICATE_DETECTED = "duplicate_detected"

    CREATED = "created"

    REJECTED = "rejected"

    ERROR = "error"


class DuplicateMatchType(str, Enum):

    EXACT_TITLE = "exact_title"

    EXACT_DESCRIPTION = "exact_description"

    SIMILAR_TEXT = "similar_text"


# ==================================================
# 4. Common input validation
# ==================================================

def validate_safe_text(value: str) -> str:

    if CONTROL_CHARACTER_PATTERN.search(value):

        raise ValueError(
            "Unsupported control characters."
        )

    normalized = unicodedata.normalize(
        "NFC",
        value
    ).strip()

    if not normalized:

        raise ValueError(
            "Text must not be empty."
        )

    return normalized


# ==================================================
# 5. Vehicle information
# ==================================================

class CaseVehicleInput(StrictSchema):

    make: str = Field(
        min_length=1,
        max_length=80
    )

    model: str = Field(
        min_length=1,
        max_length=100
    )

    model_year: int = Field(
        strict=True,
        ge=1900,
        le=2100
    )

    vehicle_category: VehicleCategory

    @field_validator("make", "model")
    @classmethod
    def validate_text(cls, value):

        return validate_safe_text(value)

    @field_validator("model_year")
    @classmethod
    def validate_model_year(cls, value):

        maximum_year = date.today().year + 1

        if value > maximum_year:

            raise ValueError(
                f"Model year cannot exceed "
                f"{maximum_year}."
            )

        return value


# ==================================================
# 6. Candidate standard references
# ==================================================

class CandidateStandardReference(StrictSchema):

    standard_id: str = Field(
        min_length=7,
        max_length=8
    )

    clause: str = Field(
        default="",
        max_length=100
    )

    relevance_note: str = Field(
        min_length=5,
        max_length=500
    )

    @field_validator("standard_id")
    @classmethod
    def validate_standard_id(cls, value):

        value = value.upper()

        if not AIS_PATTERN.fullmatch(value):

            raise ValueError(
                "Expected an AIS identifier, "
                "such as AIS-150."
            )

        return value

    @field_validator("clause")
    @classmethod
    def validate_clause(cls, value):

        if not value:

            return ""

        return validate_safe_text(value)

    @field_validator("relevance_note")
    @classmethod
    def validate_note(cls, value):

        return validate_safe_text(value)


# ==================================================
# 7. Case creation input
# ==================================================

class CaseCreationInput(StrictSchema):

    vehicle: CaseVehicleInput

    system: VehicleSystem

    component: str = Field(
        min_length=2,
        max_length=100
    )

    issue_title: str = Field(
        min_length=5,
        max_length=200
    )

    issue_description: str = Field(
        min_length=10,
        max_length=2000
    )

    operating_conditions: str = Field(
        min_length=3,
        max_length=1000
    )

    severity: Severity

    standard_references: list[
        CandidateStandardReference
    ] = Field(
        default_factory=list,
        max_length=10
    )

    @field_validator(
        "component",
        "issue_title",
        "issue_description",
        "operating_conditions"
    )
    @classmethod
    def validate_text_fields(cls, value):

        return validate_safe_text(value)

    @model_validator(mode="after")
    def validate_unique_references(self):

        keys = [
            (
                reference.standard_id,
                reference.clause.casefold()
            )
            for reference in self.standard_references
        ]

        if len(keys) != len(set(keys)):

            raise ValueError(
                "Duplicate standard references "
                "are not permitted."
            )

        return self


# ==================================================
# 8. Duplicate candidate response
# ==================================================

class DuplicateCandidate(StrictSchema):

    case_id: str = Field(
        pattern=CASE_ID_PATTERN
    )

    issue_title: str

    similarity_score: float = Field(
        ge=0.0,
        le=1.0
    )

    match_type: DuplicateMatchType

    requires_review: Literal[True] = True


# ==================================================
# 9. Investigation draft
# ==================================================

class InvestigationDraft(StrictSchema):

    draft_id: str = Field(
        min_length=1,
        max_length=100
    )

    draft_hash: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    case: CaseCreationInput

    source_type: Literal[
        "user_reported"
    ] = "user_reported"

    status: Literal["open"] = "open"

    root_cause_status: Literal[
        "unknown"
    ] = "unknown"

    root_cause: None = None

    corrective_action: None = None

    standard_verification_status: Literal[
        "candidate"
    ] = "candidate"

    regulatory_compliance_verified: Literal[
        False
    ] = False


# ==================================================
# 10. Case creation response
# ==================================================

class CaseCreationResponse(StrictSchema):

    schema_version: Literal[
        "1.0.0"
    ] = SCHEMA_VERSION

    status: CreationStatus

    message: str = Field(
        min_length=1,
        max_length=1000
    )

    case_created: bool = Field(
        strict=True
    )

    approval_required: bool = Field(
        strict=True
    )

    case_id: str | None = Field(
        default=None,
        pattern=CASE_ID_PATTERN
    )

    draft: InvestigationDraft | None = None

    duplicate_cases: list[
        DuplicateCandidate
    ] = Field(
        default_factory=list
    )

    error_code: str | None = None

    regulatory_compliance_verified: Literal[
        False
    ] = False

    limitations: list[str] = Field(
        default_factory=lambda: [
            "User-reported information is unverified.",
            "Candidate standards require engineering review.",
            "Case creation does not establish root cause.",
            "Regulatory compliance is not verified."
        ]
    )

    @model_validator(mode="after")
    def validate_response_consistency(self):

        if self.status == CreationStatus.CREATED:

            if not self.case_created:

                raise ValueError(
                    "Created status requires "
                    "case_created=True."
                )

            if not self.case_id:

                raise ValueError(
                    "Created case requires case_id."
                )

            if self.approval_required:

                raise ValueError(
                    "Created case cannot await approval."
                )

        else:

            if self.case_created:

                raise ValueError(
                    "Non-created status cannot claim "
                    "case creation."
                )

            if self.case_id is not None:

                raise ValueError(
                    "Non-created status cannot "
                    "return a new case ID."
                )

        if self.status == CreationStatus.APPROVAL_REQUIRED:

            if not self.approval_required:

                raise ValueError(
                    "Approval-required status must "
                    "require approval."
                )

            if self.draft is None:

                raise ValueError(
                    "Approval requires an investigation draft."
                )

        elif self.approval_required:

            raise ValueError(
                "Unexpected approval-required flag."
            )

        if self.status == CreationStatus.DUPLICATE_DETECTED:

            if not self.duplicate_cases:

                raise ValueError(
                    "Duplicate status requires "
                    "duplicate candidates."
                )

        if self.status == CreationStatus.ERROR:

            if not self.error_code:

                raise ValueError(
                    "Error status requires an error code."
                )

        return self
