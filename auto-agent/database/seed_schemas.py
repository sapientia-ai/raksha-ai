
"""
Pydantic schemas for synthetic automotive investigation data.
"""

from enum import Enum
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)


DATASET_VERSION = "1.0.0"


# ==========================================
# 1. BASE SCHEMA
# ==========================================

class StrictSchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )


# ==========================================
# 2. ENUMERATIONS
# ==========================================

class Severity(str, Enum):

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class CaseStatus(str, Enum):

    OPEN = "open"
    INVESTIGATING = "investigating"
    RESOLVED = "resolved"
    CLOSED = "closed"


class RootCauseStatus(str, Enum):

    UNKNOWN = "unknown"
    HYPOTHESIZED = "hypothesized"
    CONFIRMED = "confirmed"


class VehicleSystem(str, Enum):

    ADAS = "ADAS"
    BRAKING = "Braking"
    STEERING = "Steering"
    EV_BATTERY = "EV Battery"
    THERMAL = "Thermal Management"
    ELECTRICAL = "Electrical and Electronics"
    POWERTRAIN = "Powertrain"


# ==========================================
# 3. VEHICLE SCHEMA
# ==========================================

class VehicleRecord(StrictSchema):

    make: Literal["Synthetic Motors"] = (
        "Synthetic Motors"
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

    vehicle_category: Literal[
        "M1", "M2", "M3",
        "N1", "N2", "N3"
    ]


# ==========================================
# 4. STANDARD REFERENCE SCHEMA
# ==========================================

class StandardReferenceRecord(StrictSchema):

    standard_id: str = Field(
        pattern=r"^AIS-\d{3,4}$"
    )

    clause: str = ""

    relevance_note: str = Field(
        min_length=1,
        max_length=500
    )

    verification_status: Literal[
        "candidate"
    ] = "candidate"


# ==========================================
# 5. INVESTIGATION CASE SCHEMA
# ==========================================

class SyntheticInvestigationCase(StrictSchema):

    case_id: str = Field(
        pattern=r"^INV-\d{3}$"
    )

    vehicle: VehicleRecord

    system: VehicleSystem

    component: str = Field(
        min_length=1,
        max_length=100
    )

    issue_title: str = Field(
        min_length=5,
        max_length=200
    )

    issue_description: str = Field(
        min_length=20,
        max_length=2000
    )

    operating_conditions: str = Field(
        min_length=5,
        max_length=1000
    )

    severity: Severity

    root_cause: str | None = Field(
        default=None,
        min_length=5
    )

    root_cause_status: RootCauseStatus = (
        RootCauseStatus.UNKNOWN
    )

    corrective_action: str | None = Field(
        default=None,
        min_length=5
    )

    status: CaseStatus = CaseStatus.OPEN

    source_type: Literal[
        "synthetic"
    ] = "synthetic"

    standard_references: list[
        StandardReferenceRecord
    ] = Field(default_factory=list)


    # ======================================
    # CROSS-FIELD VALIDATION
    # ======================================

    @model_validator(mode="after")
    def validate_consistency(self):

        # Unknown root cause must not
        # contain a root-cause finding.

        if (
            self.root_cause_status
            == RootCauseStatus.UNKNOWN
            and self.root_cause is not None
        ):

            raise ValueError(
                "Unknown root cause must not "
                "contain a root-cause finding."
            )

        # Hypothesized or confirmed root cause
        # requires a description.

        if (
            self.root_cause_status
            != RootCauseStatus.UNKNOWN
            and not self.root_cause
        ):

            raise ValueError(
                "Hypothesized or confirmed "
                "root cause requires a description."
            )

        # Resolved or closed investigations
        # require confirmed simulated findings
        # and corrective actions.

        if self.status in {
            CaseStatus.RESOLVED,
            CaseStatus.CLOSED
        }:

            if (
                self.root_cause_status
                != RootCauseStatus.CONFIRMED
            ):

                raise ValueError(
                    "Resolved or closed synthetic "
                    "cases require a confirmed "
                    "simulated root cause."
                )

            if not self.corrective_action:

                raise ValueError(
                    "Resolved or closed cases "
                    "require corrective action."
                )

        # Reject duplicate standard references.

        reference_keys = [
            (
                reference.standard_id,
                reference.clause
            )
            for reference in self.standard_references
        ]

        if len(reference_keys) != len(
            set(reference_keys)
        ):

            raise ValueError(
                "Duplicate standard references."
            )

        return self


# ==========================================
# 6. COMPLETE DATASET SCHEMA
# ==========================================

class SyntheticDataset(StrictSchema):

    dataset_version: Literal[
        "1.0.0"
    ] = DATASET_VERSION

    dataset_name: Literal[
        "Synthetic Automotive Investigation Dataset"
    ] = "Synthetic Automotive Investigation Dataset"

    source_type: Literal[
        "synthetic"
    ] = "synthetic"

    disclaimer: str = Field(
        min_length=20
    )

    cases: list[
        SyntheticInvestigationCase
    ] = Field(
        min_length=50,
        max_length=50
    )

    @model_validator(mode="after")
    def validate_unique_cases(self):

        # Reject duplicate case identifiers.

        case_ids = [
            case.case_id
            for case in self.cases
        ]

        if len(case_ids) != len(set(case_ids)):

            raise ValueError(
                "Duplicate investigation case IDs."
            )

        # Reject duplicate investigation titles.

        titles = [
            case.issue_title.casefold()
            for case in self.cases
        ]

        if len(titles) != len(set(titles)):

            raise ValueError(
                "Duplicate investigation titles."
            )

        return self
