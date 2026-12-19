
"""
Pydantic response schemas for the
Automotive Engineering Issue Investigation Agent.

Purpose:
    - Enforce structured RAG responses.
    - Represent individual engineering claims.
    - Preserve numerical values and units.
    - Distinguish primary and referenced standards.
    - Require evidence references.
    - Enable downstream deterministic validation.

Note:
    Schema validation does not guarantee
    factual correctness or regulatory compliance.
"""

from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)


SCHEMA_VERSION = "1.0.0"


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
# 2. ENUMS
# ==========================================

class ResponseStatus(str, Enum):

    ANSWERED = "answered"

    PARTIAL = "partial"

    INSUFFICIENT_EVIDENCE = "insufficient_evidence"

    CLARIFICATION_REQUIRED = "clarification_required"


class StandardRole(str, Enum):

    PRIMARY = "primary"

    REFERENCED = "referenced"


class ComparisonOperator(str, Enum):

    EQUAL = "equal"

    MINIMUM = "minimum"

    MAXIMUM = "maximum"

    GREATER_THAN = "greater_than"

    LESS_THAN = "less_than"

    APPROXIMATE = "approximate"


# ==========================================
# 3. ENGINEERING VALUE
# ==========================================

class EngineeringValue(StrictSchema):

    quantity: str = Field(
        min_length=1,
        description=(
            "Name of the engineering quantity, "
            "such as initial test speed, "
            "deceleration or response time."
        )
    )

    value: float = Field(
        description=(
            "Numerical value explicitly "
            "supported by the evidence."
        )
    )

    unit: str = Field(
        min_length=1,
        description=(
            "Original engineering unit, "
            "such as km/h, m/s² or seconds. "
            "Use dimensionless when appropriate."
        )
    )

    operator: ComparisonOperator = Field(
        description=(
            "Comparison relationship explicitly "
            "supported by the evidence."
        )
    )

    conditions: list[str] = Field(
        description=(
            "Conditions under which the value "
            "applies. Use an empty list if "
            "no conditions are stated."
        )
    )


# ==========================================
# 4. EVIDENCE ID VALIDATION
# ==========================================

import re


EVIDENCE_ID_PATTERN = re.compile(
    r"^E[1-9][0-9]*$"
)


def validate_evidence_ids(
    evidence_ids: list[str]
) -> list[str]:

    if not evidence_ids:

        raise ValueError(
            "At least one evidence ID is required."
        )

    for evidence_id in evidence_ids:

        if not EVIDENCE_ID_PATTERN.fullmatch(
            evidence_id
        ):

            raise ValueError(
                f"Invalid evidence ID: {evidence_id}. "
                "Expected E1, E2, E3, etc."
            )

    if len(evidence_ids) != len(set(evidence_ids)):

        raise ValueError(
            "Duplicate evidence IDs are not allowed."
        )

    return evidence_ids


# ==========================================
# 5. STANDARD REFERENCE
# ==========================================

class StandardReference(StrictSchema):

    standard_id: str = Field(
        min_length=1,
        description=(
            "Standard identifier as stated "
            "in the supplied evidence. "
            "Do not invent or modify identifiers."
        )
    )

    role: StandardRole = Field(
        description=(
            "Primary standard addressing the "
            "question or a referenced standard "
            "mentioned within another standard."
        )
    )

    title: str | None = Field(
        description=(
            "Standard title when available. "
            "Otherwise null."
        )
    )

    vehicle_categories: list[str] = Field(
        description=(
            "Vehicle categories explicitly "
            "supported by evidence. "
            "Use an empty list if unspecified."
        )
    )

    applicability: str = Field(
        min_length=1,
        description=(
            "Explain the scope, conditions or "
            "limitations of applicability. "
            "Do not infer legal applicability."
        )
    )

    evidence_ids: list[str] = Field(
        min_length=1,
        description=(
            "Evidence IDs supporting this "
            "standard reference."
        )
    )

    @field_validator("evidence_ids")
    @classmethod
    def check_evidence_ids(cls, value):

        return validate_evidence_ids(value)


# ==========================================
# 6. TECHNICAL CLAIM
# ==========================================

class TechnicalClaim(StrictSchema):

    requirement: str = Field(
        min_length=1,
        description=(
            "One atomic engineering requirement "
            "or factual statement supported "
            "by retrieved evidence."
        )
    )

    standard_id: str = Field(
        min_length=1,
        description=(
            "Standard identifier supporting "
            "this requirement."
        )
    )

    clause: str | None = Field(
        description=(
            "Exact clause identifier when "
            "available. Otherwise null."
        )
    )

    vehicle_categories: list[str] = Field(
        description=(
            "Vehicle categories to which this "
            "specific requirement applies."
        )
    )

    engineering_values: list[EngineeringValue] = Field(
        description=(
            "Explicit numerical engineering values. "
            "Use an empty list for non-numerical "
            "requirements."
        )
    )

    conditions: list[str] = Field(
        description=(
            "Applicability conditions, alternatives, "
            "exceptions and test conditions. "
            "Preserve AND/OR relationships."
        )
    )

    requires_source_verification: bool = Field(
        description=(
            "True when the evidence contains "
            "ambiguous equations, corrupted tables, "
            "unclear formatting or other issues "
            "requiring original-document verification."
        )
    )

    evidence_ids: list[str] = Field(
        min_length=1,
        description=(
            "Evidence IDs supporting this claim."
        )
    )

    @field_validator("evidence_ids")
    @classmethod
    def check_evidence_ids(cls, value):

        return validate_evidence_ids(value)


# ==========================================
# 7. COMPLETE AUTOMOTIVE RAG RESPONSE
# ==========================================

class AutomotiveRAGResponse(StrictSchema):

    status: ResponseStatus = Field(
        description=(
            "Overall answer status based "
            "on available evidence."
        )
    )

    summary: str = Field(
        min_length=1,
        description=(
            "Concise summary of the supported "
            "engineering findings. Do not introduce "
            "claims absent from technical_claims."
        )
    )

    applicable_standards: list[StandardReference] = Field(
        description=(
            "Primary and referenced standards "
            "supported by the supplied evidence."
        )
    )

    technical_claims: list[TechnicalClaim] = Field(
        description=(
            "Individual evidence-supported "
            "engineering requirements."
        )
    )

    limitations: list[str] = Field(
        description=(
            "Missing evidence, incomplete coverage, "
            "extraction ambiguity and uncertainties."
        )
    )

    clarification_questions: list[str] = Field(
        description=(
            "Questions needed to clarify vehicle "
            "category, system, standard revision "
            "or investigation conditions."
        )
    )

    recommended_next_steps: list[str] = Field(
        description=(
            "Engineering investigation and "
            "verification recommendations. "
            "Do not introduce unsupported "
            "technical requirements."
        )
    )


    # --------------------------------------
    # CROSS-FIELD VALIDATION
    # --------------------------------------

    @model_validator(mode="after")
    def validate_response_consistency(self):

        # Answered and partial responses
        # must contain engineering claims.

        if self.status in {
            ResponseStatus.ANSWERED,
            ResponseStatus.PARTIAL
        }:

            if not self.technical_claims:

                raise ValueError(
                    "Answered or partial responses "
                    "must contain technical claims."
                )


        # Insufficient evidence responses
        # must not contain technical claims.

        if (
            self.status
            == ResponseStatus.INSUFFICIENT_EVIDENCE
        ):

            if self.technical_claims:

                raise ValueError(
                    "Insufficient evidence responses "
                    "cannot contain technical claims."
                )

            if not self.limitations:

                raise ValueError(
                    "Explain why evidence "
                    "is insufficient."
                )


        # Partial responses must explain
        # what information is missing.

        if self.status == ResponseStatus.PARTIAL:

            if not self.limitations:

                raise ValueError(
                    "Partial responses must "
                    "include limitations."
                )


        # Clarification responses must
        # contain at least one question.

        if (
            self.status
            == ResponseStatus.CLARIFICATION_REQUIRED
        ):

            if not self.clarification_questions:

                raise ValueError(
                    "Clarification required responses "
                    "must include clarification questions."
                )


        # Every technical claim must reference
        # a standard declared in the response.

        declared_standards = {
            standard.standard_id.casefold()
            for standard in self.applicable_standards
        }

        for claim in self.technical_claims:

            if (
                claim.standard_id.casefold()
                not in declared_standards
            ):

                raise ValueError(
                    "Technical claim references "
                    "an undeclared standard: "
                    f"{claim.standard_id}"
                )


        # A claim requiring original source
        # verification must be acknowledged.

        verification_required = any(
            claim.requires_source_verification
            for claim in self.technical_claims
        )

        if verification_required:

            if not self.limitations:

                raise ValueError(
                    "Source verification requirements "
                    "must be explained in limitations."
                )

            if self.status == ResponseStatus.ANSWERED:

                raise ValueError(
                    "Unresolved source verification "
                    "requires a non-final answer status."
                )

        return self
