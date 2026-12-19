
"""
Input and output schemas for structured
automotive investigation retrieval.
"""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)

from database.seed_schemas import (
    Severity,
    CaseStatus,
    VehicleSystem,
    RootCauseStatus
)


REPOSITORY_SCHEMA_VERSION = "1.0.0"


class RepositorySchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )


# ==========================================
# 1. SEARCH INPUT
# ==========================================

class IssueSearchInput(RepositorySchema):

    keyword: str | None = Field(
        default=None,
        min_length=1,
        max_length=200
    )

    case_id: str | None = Field(
        default=None,
        pattern=r"^INV-\d{3,}$"
    )

    make: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    model: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    model_year: int | None = Field(
        default=None,
        strict=True,
        ge=1900,
        le=2100
    )

    vehicle_category: Literal[
        "M1", "M2", "M3",
        "N1", "N2", "N3"
    ] | None = None

    system: VehicleSystem | None = None

    component: str | None = Field(
        default=None,
        min_length=1,
        max_length=100
    )

    severity: Severity | None = None

    status: CaseStatus | None = None

    root_cause_status: RootCauseStatus | None = None

    standard_id: str | None = Field(
        default=None,
        pattern=r"^AIS-\d{3,4}$"
    )

    source_type: Literal[
        "synthetic",
        "user_reported"
    ] | None = None

    unresolved_only: bool = Field(
        default=False,
        strict=True
    )

    limit: int = Field(
        default=10,
        strict=True,
        ge=1,
        le=50
    )

    offset: int = Field(
        default=0,
        strict=True,
        ge=0,
        le=10000
    )

    sort_by: Literal[
        "severity",
        "case_id",
        "created_at"
    ] = "severity"

    @field_validator(
        "keyword",
        "make",
        "model",
        "component"
    )
    @classmethod
    def reject_control_characters(cls, value):

        if value is not None:

            if any(
                ord(character) < 32
                or ord(character) == 127
                for character in value
            ):

                raise ValueError(
                    "Control characters are not allowed."
                )

        return value


# ==========================================
# 2. VEHICLE RESULT
# ==========================================

class VehicleResult(RepositorySchema):

    vehicle_id: int

    make: str

    model: str

    model_year: int

    vehicle_category: str


# ==========================================
# 3. SYSTEM RESULT
# ==========================================

class SystemResult(RepositorySchema):

    system_id: int

    system_name: str

    component: str


# ==========================================
# 4. STANDARD REFERENCE RESULT
# ==========================================

class StandardReferenceResult(RepositorySchema):

    standard_id: str

    clause: str

    relevance_note: str | None

    verification_status: str


# ==========================================
# 5. INVESTIGATION RESULT
# ==========================================

class InvestigationResult(RepositorySchema):

    case_id: str

    vehicle: VehicleResult

    system: SystemResult

    issue_title: str

    issue_description: str

    operating_conditions: str | None

    severity: Severity

    root_cause: str | None

    root_cause_status: RootCauseStatus

    corrective_action: str | None

    status: CaseStatus

    source_type: Literal[
        "synthetic",
        "user_reported"
    ]

    created_at: str

    updated_at: str

    standard_references: list[
        StandardReferenceResult
    ] = Field(default_factory=list)


# ==========================================
# 6. SEARCH RESPONSE
# ==========================================

class IssueSearchResponse(RepositorySchema):

    repository_version: str

    status: Literal[
        "success",
        "no_results"
    ]

    filters: dict

    total_matches: int

    result_count: int

    limit: int

    offset: int

    has_more: bool

    latency_ms: float

    results: list[InvestigationResult]

    disclaimer: str
