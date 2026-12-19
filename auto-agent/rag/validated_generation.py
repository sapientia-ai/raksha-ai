
"""
Validated structured generation pipeline.

Project:
    Automotive Engineering Issue Investigation Agent

Responsibilities:
    - Execute structured generation.
    - Validate schema-valid responses.
    - Enforce conservative release policy.
    - Separate internal responses from public responses.
    - Record validation latency.
    - Fail closed on validation errors.
"""

from performance_timing import timed, timed_call

import time
import logging

from structured_generation import (
    AutomotiveStructuredGenerator
)

from response_validator import (
    AutomotiveResponseValidator
)


logger = logging.getLogger(__name__)

PIPELINE_VERSION = "1.0.0"

RELEASE_POLICY_VERSION = "1.0.0"


# ==========================================
# 1. VALIDATED GENERATION ENGINE
# ==========================================

class AutomotiveValidatedGenerator:

    def __init__(
        self,
        generator: AutomotiveStructuredGenerator,
        validator=None
    ):

        self.generator = generator

        self.validator = (
            validator
            if validator is not None
            else AutomotiveResponseValidator()
        )


    # ======================================
    # 2. PUBLIC RESPONSE BUILDER
    # ======================================

    def build_public_response(
        self,
        result: dict
    ) -> dict:

        release_allowed = result.get(
            "automatic_release_allowed",
            False
        )

        validation_status = result.get(
            "evidence_validation_status",
            "not_performed"
        )

        if release_allowed:

            return {
                "status": "released",

                "answer_status": result.get(
                    "answer_status"
                ),

                "response": result.get(
                    "structured_response"
                ),

                "citations": result.get(
                    "citations", []
                ),

                "validation_status": (
                    validation_status
                ),

                "semantic_verification": (
                    "not_performed"
                ),

                "regulatory_compliance_verified": False
            }


        if validation_status == "validation_error":

            message = (
                "The response could not be validated. "
                "Please retry or request engineering review."
            )

        elif validation_status == "not_performed":

            message = (
                "A valid engineering response "
                "could not be generated."
            )

        else:

            message = (
                "The generated response requires "
                "engineering review before release."
            )


        return {
            "status": "blocked",

            "answer_status": None,

            "message": message,

            "response": None,

            "citations": [],

            "validation_status": validation_status,

            "semantic_verification": "not_performed",

            "regulatory_compliance_verified": False
        }


    # ======================================
    # 3. EXECUTE VALIDATED GENERATION
    # ======================================

    @timed('validated.generate')
    def generate(
        self,
        question: str
    ) -> dict:

        question = question.strip()

        if not question:

            raise ValueError(
                "Question cannot be empty."
            )

        pipeline_start = time.perf_counter()


        # ----------------------------------
        # STEP 1: STRUCTURED GENERATION
        # ----------------------------------

        result = self.generator.generate(
            question
        )

        result["pipeline_version"] = (
            PIPELINE_VERSION
        )

        result["release_policy_version"] = (
            RELEASE_POLICY_VERSION
        )

        result["generation_status"] = result.get(
            "status"
        )

        result["validation_report"] = None

        result["validation_ms"] = 0.0

        result["automatic_release_allowed"] = False

        result["requires_human_review"] = False

        result["release_status"] = "blocked"

        result["evidence_validation_status"] = (
            "not_performed"
        )


        # ----------------------------------
        # STEP 2: CHECK GENERATION SUCCESS
        # ----------------------------------

        schema_valid = result.get(
            "schema_validation_passed",
            False
        )

        response = result.get(
            "structured_response"
        )

        valid_generation_statuses = {
            "structured_generated_unvalidated",
            "no_results",
            "insufficient_evidence"
        }

        if (
            not schema_valid
            or response is None
            or result["generation_status"]
            not in valid_generation_statuses
        ):

            result["status"] = (
                "generation_failed"
            )

            result["requires_human_review"] = True

            return self.finalize(
                result,
                pipeline_start
            )


        # ----------------------------------
        # STEP 3: DETERMINISTIC VALIDATION
        # ----------------------------------

        validation_start = time.perf_counter()

        try:

            report = timed_call('evidence.validate', self.validator.validate, 
                response=response,

                citations=result.get(
                    "citations", []
                ),

                generation_context=result.get(
                    "generation_context", ""
                )
            )

        except Exception as error:

            logger.error(
                "Response validation failed: %s",
                type(error).__name__
            )

            result["validation_ms"] = (
                time.perf_counter()
                - validation_start
            ) * 1000

            result["evidence_validation_status"] = (
                "validation_error"
            )

            result["validation_report"] = {
                "validation_status": (
                    "validation_error"
                ),

                "error_type": (
                    type(error).__name__
                ),

                "automatic_release_allowed": False,

                "requires_human_review": True
            }

            result["status"] = "validation_error"

            result["requires_human_review"] = True

            return self.finalize(
                result,
                pipeline_start
            )


        result["validation_ms"] = (
            time.perf_counter()
            - validation_start
        ) * 1000

        result["validation_report"] = report

        validation_status = report.get(
            "validation_status",
            "unknown"
        )

        result["evidence_validation_status"] = (
            validation_status
        )


        # ----------------------------------
        # STEP 4: ENFORCE RELEASE POLICY
        # ----------------------------------

        # Both the validator's release decision
        # and the pipeline allowlist must agree.

        release_allowed = (
            report.get(
                "automatic_release_allowed"
            ) is True
            and validation_status in {
                "passed",
                "not_applicable"
            }
            and report.get("error_count") == 0
            and report.get("warning_count") == 0
            and report.get("review_count") == 0
            and report.get(
                "requires_human_review"
            ) is False
        )

        # Not-applicable validation is allowed
        # only for an empty-evidence abstention.

        if validation_status == "not_applicable":

            release_allowed = (
                release_allowed
                and response.get("status")
                == "insufficient_evidence"
                and not response.get(
                    "technical_claims"
                )
                and not response.get(
                    "applicable_standards"
                )
                and not result.get("citations")
            )

        result["automatic_release_allowed"] = (
            release_allowed
        )

        result["requires_human_review"] = (
            not release_allowed
        )


        if release_allowed:

            result["release_status"] = "released"

            if validation_status == "not_applicable":

                result["status"] = (
                    "safe_abstention"
                )

            else:

                result["status"] = (
                    "validated_response"
                )

        else:

            result["release_status"] = "blocked"

            result["status"] = (
                "human_review_required"
            )


        return self.finalize(
            result,
            pipeline_start
        )


    # ======================================
    # 4. FINALIZE RESPONSE
    # ======================================

    def finalize(
        self,
        result: dict,
        pipeline_start: float
    ) -> dict:

        result["public_response"] = (
            self.build_public_response(
                result
            )
        )

        result["pipeline_total_ms"] = (
            time.perf_counter()
            - pipeline_start
        ) * 1000

        return result
