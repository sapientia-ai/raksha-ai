
"""
Request, external API and normalized response
schemas for the NHTSA complaint integration.
"""

from datetime import date, datetime
from typing import Literal
import re

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)


SCHEMA_VERSION = "1.0.0"

NHTSA_DISCLAIMER = (
    "NHTSA complaints are publicly reported "
    "US-market incidents. They do not establish "
    "confirmed defects, verified root causes, "
    "failure rates or Indian AIS compliance."
)


# ==========================================
# 1. BASE SCHEMAS
# ==========================================

class StrictSchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )


class ExternalAPISchema(BaseModel):

    # Ignore additional external fields so that
    # API extensions do not break our integration.

    model_config = ConfigDict(
        extra="ignore",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )


# ==========================================
# 2. REQUEST SCHEMA
# ==========================================

class NHTSAComplaintSearchInput(StrictSchema):

    make: str = Field(
        min_length=1,
        max_length=80,
        description="Real vehicle manufacturer"
    )

    model: str = Field(
        min_length=1,
        max_length=100,
        description="Real vehicle model"
    )

    model_year: int = Field(
        ge=1900,
        le=2100,
        strict=True
    )

    component: str | None = Field(
        default=None,
        min_length=1,
        max_length=150
    )

    keyword: str | None = Field(
        default=None,
        min_length=1,
        max_length=200
    )

    crash_only: bool = Field(
        default=False,
        strict=True
    )

    fire_only: bool = Field(
        default=False,
        strict=True
    )

    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        strict=True
    )

    offset: int = Field(
        default=0,
        ge=0,
        le=10000,
        strict=True
    )

    @field_validator(
        "make",
        "model",
        "component",
        "keyword"
    )
    @classmethod
    def validate_text(cls, value):

        if value is None:
            return value

        if any(
            ord(char) < 32 or ord(char) == 127
            for char in value
        ):

            raise ValueError(
                "Control characters are not allowed."
            )

        return value

    @field_validator("make", "model")
    @classmethod
    def validate_vehicle_identifier(cls, value):

        if not re.fullmatch(
            r"[A-Za-z0-9 .&'()/+-]+",
            value
        ):

            raise ValueError(
                "Invalid vehicle identifier."
            )

        return value

    @field_validator("model_year")
    @classmethod
    def validate_model_year(cls, value):

        if value > date.today().year + 1:

            raise ValueError(
                "Model year is too far in the future."
            )

        return value

    def to_api_params(self) -> dict:

        # Only these three fields are sent
        # to the external NHTSA API.

        return {

            "make": self.make,

            "model": self.model,

            "modelYear": self.model_year
        }


# ==========================================
# 3. RAW EXTERNAL PRODUCT SCHEMA
# ==========================================

class NHTSARawProduct(ExternalAPISchema):

    manufacturer: str | None = None

    productMake: str | None = None

    productModel: str | None = None

    productYear: str | int | None = None

    type: str | None = None


# ==========================================
# 4. RAW EXTERNAL COMPLAINT SCHEMA
# ==========================================

class NHTSARawComplaint(ExternalAPISchema):

    odiNumber: int = Field(
        gt=0,
        strict=True
    )

    manufacturer: str | None = None

    components: str | None = None

    summary: str | None = None

    dateOfIncident: str | None = None

    dateComplaintFiled: str | None = None

    crash: bool | None = Field(
        default=None,
        strict=True
    )

    fire: bool | None = Field(
        default=None,
        strict=True
    )

    numberOfInjuries: int | None = Field(
        default=None,
        ge=0,
        strict=True
    )

    numberOfDeaths: int | None = Field(
        default=None,
        ge=0,
        strict=True
    )

    products: list[NHTSARawProduct] = Field(
        default_factory=list
    )

    # VIN is intentionally not declared.
    # ExternalAPISchema ignores this field.


# ==========================================
# 5. RAW API RESPONSE
# ==========================================

class NHTSAAPIResponse(ExternalAPISchema):

    count: int = Field(
        ge=0,
        strict=True
    )

    message: str | None = None

    results: list[NHTSARawComplaint]

    @model_validator(mode="after")
    def validate_record_count(self):

        if self.count != len(self.results):

            raise ValueError(
                "Reported API count does not "
                "match the returned records."
            )

        return self


# ==========================================
# 6. NORMALIZED VEHICLE SCHEMA
# ==========================================

class NormalizedVehicle(StrictSchema):

    manufacturer: str | None = None

    make: str | None = None

    model: str | None = None

    model_year: int | None = Field(
        default=None,
        ge=1900,
        le=2100,
        strict=True
    )

    product_type: str | None = None


# ==========================================
# 7. NORMALIZED COMPLAINT SCHEMA
# ==========================================

class NormalizedComplaint(StrictSchema):

    complaint_id: str = Field(
        pattern=r"^NHTSA-\d+$"
    )

    odi_number: int = Field(
        gt=0,
        strict=True
    )

    manufacturer: str | None = None

    vehicles: list[NormalizedVehicle]

    components_raw: str | None = None

    summary: str | None = None

    incident_date: date | None = None

    complaint_filed_date: date | None = None

    crash_reported: bool | None = Field(
        default=None,
        strict=True
    )

    fire_reported: bool | None = Field(
        default=None,
        strict=True
    )

    injuries_reported: int | None = Field(
        default=None,
        ge=0,
        strict=True
    )

    deaths_reported: int | None = Field(
        default=None,
        ge=0,
        strict=True
    )

    source: Literal["NHTSA"] = "NHTSA"

    source_type: Literal[
        "public_complaint"
    ] = "public_complaint"

    jurisdiction: Literal[
        "United States"
    ] = "United States"

    verification_status: Literal[
        "unverified_consumer_report"
    ] = "unverified_consumer_report"

    root_cause_status: Literal[
        "unknown"
    ] = "unknown"

    source_url: str

    retrieved_at: datetime

    redaction_status: Literal[
        "not_processed",
        "pattern_redaction_applied"
    ] = "not_processed"

    normalization_warnings: list[str] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_complaint_identity(self):

        expected_id = (
            f"NHTSA-{self.odi_number}"
        )

        if self.complaint_id != expected_id:

            raise ValueError(
                "Complaint ID does not match ODI number."
            )

        return self


# ==========================================
# 8. NORMALIZED SEARCH RESPONSE
# ==========================================

class NHTSAComplaintSearchResponse(StrictSchema):

    schema_version: Literal[
        "1.0.0"
    ] = SCHEMA_VERSION

    status: Literal[
        "success",
        "no_results",
        "partial",
        "error"
    ]

    request: NHTSAComplaintSearchInput

    api_record_count: int = Field(ge=0)

    normalized_record_count: int = Field(ge=0)

    invalid_record_count: int = Field(ge=0)

    duplicate_record_count: int = Field(ge=0)

    total_matches: int = Field(ge=0)

    result_count: int = Field(ge=0)

    has_more: bool

    api_latency_ms: float | None = Field(
        default=None,
        ge=0
    )

    total_latency_ms: float = Field(ge=0)

    results: list[NormalizedComplaint]

    warnings: list[str] = Field(
        default_factory=list
    )

    error_code: str | None = None

    error_message: str | None = None

    disclaimer: str = NHTSA_DISCLAIMER

    @model_validator(mode="after")
    def validate_response(self):

        if self.result_count != len(self.results):

            raise ValueError(
                "Result count mismatch."
            )

        if self.result_count > self.request.limit:

            raise ValueError(
                "Result count exceeds requested limit."
            )

        if self.total_matches > self.normalized_record_count:

            raise ValueError(
                "Matched count exceeds normalized count."
            )

        if self.result_count > self.total_matches:

            raise ValueError(
                "Result count exceeds total matches."
            )

        if self.status == "error":

            if not self.error_code or not self.error_message:

                raise ValueError(
                    "Error response requires error details."
                )

            if self.results:

                raise ValueError(
                    "Error response cannot contain results."
                )

        else:

            if self.error_code or self.error_message:

                raise ValueError(
                    "Non-error response contains error details."
                )

            expected_has_more = (
                self.request.offset + self.result_count
                < self.total_matches
            )

            if self.has_more != expected_has_more:

                raise ValueError(
                    "Pagination status mismatch."
                )

        if self.status == "no_results" and self.results:

            raise ValueError(
                "No-result response cannot contain results."
            )

        if self.status == "success" and not self.results:

            raise ValueError(
                "Successful response requires results."
            )

        return self
