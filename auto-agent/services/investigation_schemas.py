
"""
Unified investigation retrieval schemas.

Combines local synthetic investigations and
public NHTSA complaints without merging
their evidence semantics.
"""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)

from database.repository_schemas import (
    IssueSearchInput,
    IssueSearchResponse
)

from integrations.nhtsa_schemas import (
    NHTSAComplaintSearchInput,
    NHTSAComplaintSearchResponse
)


SCHEMA_VERSION = "1.0.0"

UNIFIED_DISCLAIMER = (
    "Local synthetic investigations are fictional. "
    "User-reported local cases and public NHTSA "
    "complaints are not independently verified. "
    "Similar symptoms do not establish a shared "
    "root cause, confirmed defect or regulatory "
    "compliance."
)


class StrictSchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )


# ==========================================
# 1. UNIFIED REQUEST
# ==========================================

class UnifiedIssueSearchInput(StrictSchema):

    source: Literal[
        "local",
        "public",
        "both"
    ]

    local_query: IssueSearchInput | None = None

    public_query: NHTSAComplaintSearchInput | None = None

    @model_validator(mode="after")
    def validate_source_queries(self):

        if self.source in ("local", "both"):

            if self.local_query is None:

                raise ValueError(
                    "Local query is required."
                )

        elif self.local_query is not None:

            raise ValueError(
                "Local query was not requested."
            )

        if self.source in ("public", "both"):

            if self.public_query is None:

                raise ValueError(
                    "Public query is required."
                )

        elif self.public_query is not None:

            raise ValueError(
                "Public query was not requested."
            )

        if self.public_query is not None:

            make = self.public_query.make.casefold()

            model = self.public_query.model.casefold()

            if (

                make == "synthetic motors"

                or model.startswith("prototype ")
            ):

                raise ValueError(
                    "Synthetic vehicles cannot be "
                    "submitted to the public API."
                )

        return self


# ==========================================
# 2. INDIVIDUAL SOURCE RESULT
# ==========================================

class SourceExecutionResult(StrictSchema):

    source: Literal["local", "public"]

    status: Literal[
        "success",
        "no_results",
        "partial",
        "error",
        "not_requested"
    ]

    total_matches: int = Field(ge=0)

    result_count: int = Field(ge=0)

    latency_ms: float = Field(ge=0)

    local_data: IssueSearchResponse | None = None

    public_data: NHTSAComplaintSearchResponse | None = None

    error_code: str | None = None

    error_message: str | None = None

    warnings: list[str] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_source_result(self):

        if self.source == "local":

            if self.public_data is not None:

                raise ValueError(
                    "Public data in local result."
                )

            data = self.local_data

        else:

            if self.local_data is not None:

                raise ValueError(
                    "Local data in public result."
                )

            data = self.public_data

        if self.result_count > self.total_matches:

            raise ValueError(
                "Result count exceeds total matches."
            )

        if self.status in (
            "error",
            "not_requested"
        ):

            if (

                data is not None

                or self.result_count != 0

                or self.total_matches != 0
            ):

                raise ValueError(
                    "Inactive or failed source "
                    "cannot contain evidence."
                )

        else:

            if data is None:

                raise ValueError(
                    "Source response data is required."
                )

            if (

                self.result_count != data.result_count

                or self.total_matches != data.total_matches

                or self.status != data.status
            ):

                raise ValueError(
                    "Source response mismatch."
                )

        if self.status == "error":

            if not self.error_code or not self.error_message:

                raise ValueError(
                    "Source error details are required."
                )

        elif self.error_code or self.error_message:

            raise ValueError(
                "Unexpected source error details."
            )

        return self


# ==========================================
# 3. UNIFIED RESPONSE
# ==========================================

class UnifiedIssueSearchResponse(StrictSchema):

    schema_version: Literal[
        "1.0.0"
    ] = SCHEMA_VERSION

    service_version: str

    status: Literal[
        "success",
        "no_results",
        "partial",
        "error"
    ]

    request: UnifiedIssueSearchInput

    local: SourceExecutionResult

    public: SourceExecutionResult

    requested_source_count: int = Field(
        ge=1,
        le=2
    )

    completed_source_count: int = Field(
        ge=0,
        le=2
    )

    failed_source_count: int = Field(
        ge=0,
        le=2
    )

    total_matches: int = Field(ge=0)

    total_results: int = Field(ge=0)

    total_latency_ms: float = Field(ge=0)

    warnings: list[str] = Field(
        default_factory=list
    )

    disclaimer: str = UNIFIED_DISCLAIMER

    @model_validator(mode="after")
    def validate_summary(self):

        if self.local.source != "local":

            raise ValueError(
                "Invalid local source."
            )

        if self.public.source != "public":

            raise ValueError(
                "Invalid public source."
            )

        sources = [
            self.local,
            self.public
        ]

        active = [

            item for item in sources

            if item.status != "not_requested"
        ]

        expected_sources = (

            {"local", "public"}

            if self.request.source == "both"

            else {self.request.source}
        )

        if {item.source for item in active} != expected_sources:

            raise ValueError(
                "Requested source mismatch."
            )

        failed = sum(

            item.status == "error"

            for item in active
        )

        if self.requested_source_count != len(active):

            raise ValueError(
                "Requested source count mismatch."
            )

        if self.failed_source_count != failed:

            raise ValueError(
                "Failed source count mismatch."
            )

        if self.completed_source_count != len(active) - failed:

            raise ValueError(
                "Completed source count mismatch."
            )

        if self.total_results != sum(

            item.result_count for item in active
        ):

            raise ValueError(
                "Total result count mismatch."
            )

        if self.total_matches != sum(

            item.total_matches for item in active
        ):

            raise ValueError(
                "Total match count mismatch."
            )

        if failed == len(active):

            expected_status = "error"

        elif failed or any(

            item.status == "partial"

            for item in active
        ):

            expected_status = "partial"

        elif self.total_results == 0:

            expected_status = "no_results"

        else:

            expected_status = "success"

        if self.status != expected_status:

            raise ValueError(
                "Unified execution status mismatch."
            )

        return self
