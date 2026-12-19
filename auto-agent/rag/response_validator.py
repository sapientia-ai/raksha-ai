
"""
Deterministic response validation for the
Automotive Engineering Issue Investigation Agent.

Validation scope:
    - Evidence registry integrity
    - Evidence ID existence
    - Standard identity and ownership
    - Standard revision verification
    - Clause presence and ownership
    - Numerical value presence
    - Measurement unit checks
    - Vehicle category presence
    - Source verification requirements

Important:
    These checks are not semantic entailment checks
    and do not certify regulatory compliance.
"""

import json
import re
import unicodedata

from decimal import Decimal, InvalidOperation
from collections import Counter

from response_schema import (
    AutomotiveRAGResponse,
    ResponseStatus,
    StandardRole
)


VALIDATOR_VERSION = "1.1.0"


# ==========================================
# 1. REGULAR EXPRESSIONS
# ==========================================

STANDARD_PATTERN = re.compile(
    r"\b(AIS|IS)\s*[-–—]?\s*(\d+)"
    r"(?:\s*:\s*(\d{4}))?"
    r"(?!\d)",
    flags=re.IGNORECASE
)


NUMBER_PATTERN = re.compile(
    r"(?<![\w.])"
    r"[-+]?\d+(?:\.\d+)?"
    r"(?![\w.])"
)


CATEGORY_PATTERN = re.compile(
    r"\b(?:M[123]?|N[123]?|L[1-7]?|T[1-5]?)\b"
)


# ==========================================
# 2. NORMALIZATION HELPERS
# ==========================================

def normalize_text(value: str) -> str:

    value = unicodedata.normalize(
        "NFKC",
        str(value or "")
    )

    value = value.replace("–", "-")
    value = value.replace("—", "-")
    value = value.replace("−", "-")

    value = re.sub(
        r"\s+",
        " ",
        value
    )

    return value.strip()


def extract_standard_references(
    text: str
) -> set[tuple]:

    references = set()

    for match in STANDARD_PATTERN.finditer(
        normalize_text(text)
    ):

        family, number, year = match.groups()

        references.add(
            (
                family.upper(),
                int(number),
                year
            )
        )

    return references


def get_standard_identity(
    standard_id: str
):

    match = STANDARD_PATTERN.search(
        normalize_text(standard_id)
    )

    if not match:
        return None

    family, number, year = match.groups()

    return (
        family.upper(),
        int(number),
        year
    )


def get_base_identity(
    standard_id: str
):

    identity = get_standard_identity(
        standard_id
    )

    if identity is None:
        return None

    return identity[:2]


def extract_numbers(text: str) -> set:

    values = set()

    text = normalize_text(text)

    for match in NUMBER_PATTERN.finditer(text):

        try:

            values.add(
                Decimal(match.group())
            )

        except InvalidOperation:

            continue

    return values


# ==========================================
# 3. ENGINEERING CHECK HELPERS
# ==========================================

def contains_clause(
    text: str,
    clause: str
) -> bool:

    if not clause:
        return True

    pattern = (
        r"(?<![\w.-])"
        + re.escape(normalize_text(clause))
        + r"(?![\w.-])"
    )

    return bool(
        re.search(
            pattern,
            normalize_text(text),
            flags=re.IGNORECASE
        )
    )

def normalize_category_text(text: str) -> str:
    """
    Normalize selected PDF extraction artifacts
    for vehicle-category detection only.

    Does not modify original evidence.
    Does not reconstruct ambiguous equations.
    """

    text = normalize_text(text)

    # Example:
    # km/hM3: -> km/h M3:

    text = re.sub(
        r"(km/h|m/s2|m/s\^2|mm|kg)"
        r"(?=(?:M[123]|N[123]|L[1-7])\s*:)",
        r"\1 ",
        text
    )

    return text

def contains_vehicle_category(
    text: str,
    category: str
) -> bool:

    text = normalize_category_text(text)

    category = normalize_text(category)

    if not CATEGORY_PATTERN.fullmatch(category):
        return False

    pattern = (
        r"(?<![A-Za-z0-9])"
        + re.escape(category)
        + r"(?![A-Za-z0-9])"
    )

    return bool(
        re.search(pattern, text)
    )

def contains_expression_in_unit(
    unit: str
) -> bool:

    unit = normalize_text(unit)

    # Valid units can contain "/", "-", "^",
    # digits and exponents.
    # Do not reject these characters alone.

    # Example invalid unit:
    # v + (2v^2/130)

    if re.search(
        r"\s[+=]\s",
        unit
    ):

        return True

    if re.search(
        r"[=<>≤≥]",
        unit
    ):

        return True

    # Arithmetic expressions involving
    # common engineering variables.

    if re.search(
        r"\b[vxt]\s*\+",
        unit,
        flags=re.IGNORECASE
    ):

        return True

    if re.search(
        r"\d+\s*[vxt]\s*[\^*/+]",
        unit,
        flags=re.IGNORECASE
    ):

        return True

    return False


def contains_potential_equation_ambiguity(
    text: str
) -> bool:

    text = normalize_text(text)

    # Detect selected PDF extraction patterns
    # where category labels and mathematical
    # coefficients appear concatenated.
    #
    # Example:
    # Category M2, M30.15 v + ...

    pattern = (
        r"\b(?:M[123]|N[123])"
        r"\d+\.\d+\s*[vxt]\b"
    )

    return bool(
        re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )
    )


# ==========================================
# 4. VALIDATION ENGINE
# ==========================================

class AutomotiveResponseValidator:

    def __init__(self):

        self.version = VALIDATOR_VERSION


    def validate(
        self,
        response: AutomotiveRAGResponse | dict,
        citations: list[dict],
        generation_context: str
    ) -> dict:

        if not isinstance(
            response,
            AutomotiveRAGResponse
        ):

            response = (
                AutomotiveRAGResponse.model_validate(
                    response
                )
            )

        issues = []

        checked_claims = 0

        checked_standards = 0

        checked_values = 0


        # ----------------------------------
        # ISSUE REPORTING
        # ----------------------------------

        def add_issue(
            rule_id: str,
            severity: str,
            field: str,
            message: str,
            evidence_ids=None
        ):

            issues.append(
                {
                    "rule_id": rule_id,
                    "severity": severity,
                    "field": field,
                    "message": message,
                    "evidence_ids": (
                        evidence_ids or []
                    )
                }
            )


        # ----------------------------------
        # V013: EVIDENCE REGISTRY INTEGRITY
        # ----------------------------------

        registry = {}

        for citation in citations:

            evidence_id = citation.get(
                "evidence_id"
            )

            if not evidence_id:

                add_issue(
                    "V013",
                    "error",
                    "citations",
                    "Citation has no evidence ID."
                )

                continue

            if evidence_id in registry:

                add_issue(
                    "V013",
                    "error",
                    "citations",
                    "Duplicate evidence ID.",
                    [evidence_id]
                )

                continue

            registry[evidence_id] = citation


        # ----------------------------------
        # PARSE EXACT GENERATION CONTEXT
        # ----------------------------------

        context_registry = {}

        try:

            blocks = (
                json.loads(generation_context)
                if generation_context.strip()
                else []
            )

            if not isinstance(blocks, list):

                raise ValueError(
                    "Context must be a JSON list."
                )

            for block in blocks:

                if not isinstance(block, dict):

                    raise ValueError(
                        "Invalid evidence block."
                    )

                evidence_id = block.get(
                    "evidence_id"
                )

                passage = block.get("passage")

                if (
                    not evidence_id
                    or not isinstance(passage, str)
                    or not passage.strip()
                ):

                    add_issue(
                        "V013",
                        "error",
                        "generation_context",
                        "Missing evidence ID or passage."
                    )

                    continue

                if evidence_id in context_registry:

                    add_issue(
                        "V013",
                        "error",
                        "generation_context",
                        "Duplicate context evidence ID.",
                        [evidence_id]
                    )

                    continue

                context_registry[evidence_id] = block

        except (
            json.JSONDecodeError,
            ValueError,
            TypeError
        ):

            add_issue(
                "V013",
                "error",
                "generation_context",
                "Evidence context could not be parsed."
            )


        if set(registry) != set(context_registry):

            add_issue(
                "V013",
                "error",
                "generation_context",
                "Citation registry and context IDs differ."
            )


        for evidence_id in (
            set(registry) & set(context_registry)
        ):

            source_standard = registry[
                evidence_id
            ].get("ais_code")

            context_standard = context_registry[
                evidence_id
            ].get("standard")

            if normalize_text(
                source_standard
            ) != normalize_text(
                context_standard
            ):

                add_issue(
                    "V013",
                    "error",
                    "generation_context",
                    "Context standard differs from registry.",
                    [evidence_id]
                )


        # ----------------------------------
        # EVIDENCE ACCESS HELPERS
        # ----------------------------------

        def check_evidence_ids(
            evidence_ids,
            field
        ):

            valid_ids = []

            for evidence_id in evidence_ids:

                if (
                    evidence_id not in registry
                    or evidence_id not in context_registry
                ):

                    add_issue(
                        "V001",
                        "error",
                        field,
                        f"Unknown evidence ID: {evidence_id}",
                        [evidence_id]
                    )

                else:

                    valid_ids.append(
                        evidence_id
                    )

            return valid_ids


        def get_passage(evidence_id):

            return context_registry[
                evidence_id
            ]["passage"]


        def get_combined_passages(
            evidence_ids
        ):

            return "\n".join(
                get_passage(evidence_id)
                for evidence_id in evidence_ids
            )


        def get_source_identity(
            evidence_id
        ):

            return get_base_identity(
                registry[evidence_id].get(
                    "ais_code", ""
                )
            )


        # ----------------------------------
        # V014: POSSIBLE OVER-ABSTENTION
        # ----------------------------------

        if (
            response.status
            == ResponseStatus.INSUFFICIENT_EVIDENCE
            and context_registry
        ):

            add_issue(
                "V014",
                "review",
                "status",
                (
                    "Model abstained despite available "
                    "evidence. Review whether useful "
                    "partial findings could be provided."
                ),
                list(context_registry)
            )


        # ----------------------------------
        # VALIDATE STANDARD DECLARATIONS
        # ----------------------------------

        seen_standards = set()

        for index, standard in enumerate(
            response.applicable_standards
        ):

            checked_standards += 1

            field = (
                f"applicable_standards[{index}]"
            )

            identity = get_standard_identity(
                standard.standard_id
            )

            normalized_id = normalize_text(
                standard.standard_id
            ).casefold()

            # Keep revisions distinct.
            # Do not merge different versions
            # of the same standard.

            if normalized_id in seen_standards:

                add_issue(
                    "V002",
                    "warning",
                    field,
                    "Duplicate standard declaration.",
                    standard.evidence_ids
                )

            seen_standards.add(
                normalized_id
            )

            valid_ids = check_evidence_ids(
                standard.evidence_ids,
                field + ".evidence_ids"
            )

            if not valid_ids:
                continue

            combined = get_combined_passages(
                valid_ids
            )

            source_identities = {
                get_source_identity(evidence_id)
                for evidence_id in valid_ids
            }

            mentioned_standards = (
                extract_standard_references(
                    combined
                )
            )

            mentioned_bases = {
                reference[:2]
                for reference in mentioned_standards
            }


            if identity is None:

                add_issue(
                    "V004",
                    "warning",
                    field + ".standard_id",
                    (
                        "Standard identifier format is "
                        "outside the supported AIS/IS parser."
                    ),
                    valid_ids
                )

                continue


            base_identity = identity[:2]


            # V003: Primary standard must be
            # represented by a cited source.

            if standard.role == StandardRole.PRIMARY:

                if base_identity not in source_identities:

                    add_issue(
                        "V003",
                        "error",
                        field,
                        (
                            f"Primary standard "
                            f"{standard.standard_id} "
                            "does not match cited sources."
                        ),
                        valid_ids
                    )


            # V004: Referenced standard must
            # appear in the cited passage.

            elif (
                standard.role
                == StandardRole.REFERENCED
            ):

                if (
                    base_identity not in mentioned_bases
                    and base_identity not in source_identities
                ):

                    add_issue(
                        "V004",
                        "error",
                        field,
                        (
                            f"Referenced standard "
                            f"{standard.standard_id} "
                            "was not found in cited evidence."
                        ),
                        valid_ids
                    )


            # V012: Verify explicit year.

            year = identity[2]

            if year is not None:

                source_text = "\n".join(
                    str(
                        registry[evidence_id].get(
                            "ais_code", ""
                        )
                    )
                    + " "
                    + str(
                        registry[evidence_id].get(
                            "title", ""
                        )
                    )
                    for evidence_id in valid_ids
                )

                all_references = (
                    extract_standard_references(
                        combined + "\n" + source_text
                    )
                )

                if identity not in all_references:

                    add_issue(
                        "V012",
                        "warning",
                        field + ".standard_id",
                        (
                            f"Explicit standard year {year} "
                            "could not be verified."
                        ),
                        valid_ids
                    )


        # ----------------------------------
        # VALIDATE TECHNICAL CLAIMS
        # ----------------------------------

        for index, claim in enumerate(
            response.technical_claims
        ):

            checked_claims += 1

            field = f"technical_claims[{index}]"

            valid_ids = check_evidence_ids(
                claim.evidence_ids,
                field + ".evidence_ids"
            )

            if not valid_ids:
                continue

            combined = get_combined_passages(
                valid_ids
            )

            claim_identity = get_base_identity(
                claim.standard_id
            )


            # ----------------------------------
            # V005: CLAUSE PRESENCE
            # V011: CLAUSE OWNERSHIP
            # ----------------------------------

            if claim.clause:

                matching_ids = [
                    evidence_id
                    for evidence_id in valid_ids
                    if contains_clause(
                        get_passage(evidence_id),
                        claim.clause
                    )
                ]

                if not matching_ids:

                    add_issue(
                        "V005",
                        "warning",
                        field + ".clause",
                        (
                            f"Clause {claim.clause} "
                            "not found in cited passages."
                        ),
                        valid_ids
                    )

                elif claim_identity is not None:

                    matching_sources = {
                        get_source_identity(evidence_id)
                        for evidence_id in matching_ids
                    }

                    if (
                        claim_identity
                        not in matching_sources
                        and None not in matching_sources
                    ):

                        add_issue(
                            "V011",
                            "error",
                            field + ".clause",
                            (
                                f"Clause {claim.clause} "
                                "appears in a different "
                                "source standard than "
                                f"{claim.standard_id}. "
                                "Clause ownership is not "
                                "established by the citation."
                            ),
                            matching_ids
                        )


            # ----------------------------------
            # V008: VEHICLE CATEGORY PRESENCE
            # ----------------------------------

            for category in claim.vehicle_categories:

                if not contains_vehicle_category(
                    combined,
                    category
                ):

                    add_issue(
                        "V008",
                        "warning",
                        field + ".vehicle_categories",
                        (
                            f"Vehicle category {category} "
                            "not explicitly found in "
                            "cited passages."
                        ),
                        valid_ids
                    )


            # ----------------------------------
            # V006 AND V007: ENGINEERING VALUES
            # ----------------------------------

            available_numbers = extract_numbers(
                combined
            )

            for value_index, engineering_value in enumerate(
                claim.engineering_values
            ):

                checked_values += 1

                value_field = (
                    field
                    + f".engineering_values[{value_index}]"
                )


                # V006: Invalid equation-like unit.

                if contains_expression_in_unit(
                    engineering_value.unit
                ):

                    add_issue(
                        "V006",
                        "error",
                        value_field + ".unit",
                        (
                            "Mathematical expression "
                            "detected in measurement unit: "
                            f"{engineering_value.unit}"
                        ),
                        valid_ids
                    )


                # V007: Numerical value presence.

                numerical_value = Decimal(
                    str(engineering_value.value)
                )

                if (
                    numerical_value
                    not in available_numbers
                ):

                    add_issue(
                        "V007",
                        "warning",
                        value_field + ".value",
                        (
                            f"Numerical value "
                            f"{engineering_value.value} "
                            "not explicitly found in "
                            "cited passages."
                        ),
                        valid_ids
                    )


            # ----------------------------------
            # V009: SOURCE VERIFICATION
            # ----------------------------------

            if claim.requires_source_verification:

                add_issue(
                    "V009",
                    "review",
                    field,
                    (
                        "Claim explicitly requires "
                        "original-source verification."
                    ),
                    valid_ids
                )

            elif contains_potential_equation_ambiguity(
                combined
            ):

                add_issue(
                    "V009",
                    "review",
                    field,
                    (
                        "Potential equation extraction "
                        "ambiguity detected in cited evidence."
                    ),
                    valid_ids
                )


        # ----------------------------------
        # V010: RESPONSE STATUS CONSISTENCY
        # ----------------------------------

        critical_issues = any(
            issue["severity"] in {
                "error",
                "review"
            }
            for issue in issues
        )

        if (
            response.status
            == ResponseStatus.ANSWERED
            and critical_issues
        ):

            add_issue(
                "V010",
                "error",
                "status",
                (
                    "Response marked as answered "
                    "despite unresolved validation "
                    "or source verification issues."
                )
            )


        # ----------------------------------
        # FINAL VALIDATION REPORT
        # ----------------------------------

        counts = Counter(
            issue["severity"]
            for issue in issues
        )

        error_count = counts["error"]

        warning_count = counts["warning"]

        review_count = counts["review"]

        if error_count:

            validation_status = "failed"

        elif review_count:

            validation_status = "review_required"

        elif warning_count:

            validation_status = (
                "passed_with_warnings"
            )

        elif (
            response.status
            == ResponseStatus.INSUFFICIENT_EVIDENCE
            and not registry
            and not response.technical_claims
            and not response.applicable_standards
        ):

            validation_status = "not_applicable"

        else:

            validation_status = "passed"


        return {
            "validator_version": self.version,

            "validation_status": validation_status,

            "error_count": error_count,

            "warning_count": warning_count,

            "review_count": review_count,

            "checked_standards": checked_standards,

            "checked_claims": checked_claims,

            "checked_engineering_values": (
                checked_values
            ),

            "available_evidence_count": len(registry),

            "issues": issues,

            "rule_counts": dict(
                Counter(
                    issue["rule_id"]
                    for issue in issues
                )
            ),

            "semantic_verification": "not_performed",

            "regulatory_compliance_verified": False,

            "requires_human_review": bool(issues),

            "automatic_release_allowed": (
                validation_status in {
                    "passed",
                    "not_applicable"
                }
            )
        }
