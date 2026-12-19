
"""
Investigation case creation and human approval service.

Version: 1.0.0

Only prepare_case() may be exposed as an LLM tool.

approve_case() and reject_case() must be called
from the trusted application review workflow.
"""

from pydantic import ValidationError

from database.case_creation_schemas import (
    CaseCreationInput,
    CaseCreationResponse,
    DuplicateCandidate
)

from database.duplicate_detector import (
    AutomotiveDuplicateDetector,
    DuplicateDetectionError
)

from database.case_write_repository import (
    AutomotiveCaseWriteRepository
)

from services.case_security import (
    validate_case_security,
    CaseSecurityError
)

from services.approval_registry import (
    ApprovalRegistry,
    ApprovalError
)


SERVICE_VERSION = "1.0.0"


# ==================================================
# 1. Case creation service
# ==================================================

class AutomotiveCaseCreationService:

    def __init__(
        self,
        approval_registry: ApprovalRegistry,
        duplicate_detector=None,
        write_repository=None
    ):

        self.approval_registry = approval_registry

        self.duplicate_detector = (
            duplicate_detector
            if duplicate_detector is not None
            else AutomotiveDuplicateDetector()
        )

        self.write_repository = (
            write_repository
            if write_repository is not None
            else AutomotiveCaseWriteRepository(
                duplicate_detector=self.duplicate_detector
            )
        )

    # ----------------------------------------------
    # Build standard response
    # ----------------------------------------------

    @staticmethod
    def _response(
        response: CaseCreationResponse
    ) -> dict:

        return {
            "service_version": SERVICE_VERSION,

            **response.model_dump(
                mode="json"
            )
        }

    # ----------------------------------------------
    # Controlled error response
    # ----------------------------------------------

    def _error(
        self,
        code: str,
        message: str
    ) -> dict:

        return self._response(
            CaseCreationResponse(
                status="error",
                message=message,
                case_created=False,
                approval_required=False,
                error_code=code
            )
        )

    # ----------------------------------------------
    # Prepare investigation draft
    # ----------------------------------------------

    def prepare_case(
        self,
        case: CaseCreationInput | dict
    ) -> dict:

        try:

            if isinstance(case, CaseCreationInput):

                case = case.model_dump(
                    mode="python"
                )

            validated_case = (
                CaseCreationInput.model_validate(
                    case
                )
            )

            # Privacy and injection screening.

            validate_case_security(
                validated_case
            )

            # Read-only duplicate check.

            duplicate_result = (
                self.duplicate_detector.detect(
                    validated_case
                )
            )

            if duplicate_result["duplicate_found"]:

                return self._response(
                    CaseCreationResponse(
                        status="duplicate_detected",

                        message=(
                            "A potential duplicate "
                            "investigation already exists."
                        ),

                        case_created=False,

                        approval_required=False,

                        duplicate_cases=[
                            DuplicateCandidate.model_validate(
                                item
                            )

                            for item in duplicate_result[
                                "duplicate_cases"
                            ]
                        ]
                    )
                )

            # Store the pending draft.

            draft = self.approval_registry.register(
                validated_case
            )

            return self._response(
                CaseCreationResponse(
                    status="approval_required",

                    message=(
                        "Review the investigation draft. "
                        "No database write has been performed."
                    ),

                    case_created=False,

                    approval_required=True,

                    draft=draft
                )
            )

        except ValidationError:

            return self._error(
                "INVALID_CASE_INPUT",
                "Investigation input validation failed."
            )

        except CaseSecurityError as exc:

            return self._error(
                "CASE_SECURITY_REJECTED",
                str(exc)
            )

        except DuplicateDetectionError:

            return self._error(
                "DUPLICATE_CHECK_FAILED",
                "Unable to verify existing investigations."
            )

        except ApprovalError as exc:

            return self._error(
                exc.code,
                str(exc)
            )

        except Exception:

            return self._error(
                "CASE_PREPARATION_FAILED",
                "Unable to prepare investigation draft."
            )

    # ----------------------------------------------
    # Approve and execute
    # ----------------------------------------------

    def approve_case(
        self,
        draft_id: str,
        draft_hash: str,
        reviewer_id: str
    ) -> dict:

        try:

            # Approval is consumed before execution.
            # This operation is protected by a lock.

            draft = (
                self.approval_registry
                .approve_and_consume(
                    draft_id=draft_id,
                    draft_hash=draft_hash,
                    reviewer_id=reviewer_id
                )
            )

            # Revalidate before database execution.

            case = CaseCreationInput.model_validate(
                draft.case.model_dump(
                    mode="python"
                )
            )

            validate_case_security(case)

        except ApprovalError as exc:

            return self._error(
                exc.code,
                str(exc)
            )

        except (
            ValidationError,
            CaseSecurityError
        ):

            return self._error(
                "APPROVED_DRAFT_INVALID",
                "Approved draft failed revalidation."
            )

        except Exception:

            return self._error(
                "APPROVAL_VALIDATION_FAILED",
                "Unable to verify investigation approval."
            )

        # ------------------------------------------
        # Execute the transactional repository
        # ------------------------------------------

        try:

            repository_result = (
                self.write_repository.create_case(
                    case
                )
            )

            response = (
                CaseCreationResponse.model_validate(
                    repository_result["response"]
                )
            )

            if (
                response.case_created
                and repository_result[
                    "transaction_status"
                ] != "committed"
            ):

                raise RuntimeError(
                    "Inconsistent repository result."
                )

            result = self._response(response)

            result["execution_metadata"] = {
                "draft_id": draft_id,

                "approval_consumed": True,

                "transaction_status":
                    repository_result[
                        "transaction_status"
                    ],

                "repository_version":
                    repository_result[
                        "repository_version"
                    ],

                "latency_ms":
                    repository_result[
                        "latency_ms"
                    ]
            }

            return result

        except Exception:

            # The write outcome may be uncertain.
            # Do not automatically retry.

            return {
                "service_version": SERVICE_VERSION,

                "status": "error",

                "message": (
                    "Write outcome could not be verified. "
                    "Reconcile database state before retrying."
                ),

                "case_created": None,

                "approval_required": False,

                "error_code": "WRITE_OUTCOME_UNCERTAIN",

                "approval_consumed": True,

                "regulatory_compliance_verified": False
            }

    # ----------------------------------------------
    # Reject investigation
    # ----------------------------------------------

    def reject_case(
        self,
        draft_id: str,
        draft_hash: str,
        reviewer_id: str
    ) -> dict:

        try:

            self.approval_registry.reject(
                draft_id=draft_id,
                draft_hash=draft_hash,
                reviewer_id=reviewer_id
            )

            return self._response(
                CaseCreationResponse(
                    status="rejected",

                    message=(
                        "Investigation draft rejected. "
                        "No database write performed."
                    ),

                    case_created=False,

                    approval_required=False
                )
            )

        except ApprovalError as exc:

            return self._error(
                exc.code,
                str(exc)
            )

        except Exception:

            return self._error(
                "CASE_REJECTION_FAILED",
                "Unable to reject investigation draft."
            )
