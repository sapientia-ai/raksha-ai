
"""
MCP Case Proposal Bridge.

Version: 1.1.0

Responsibilities:
    - Receive investigation proposals from MCP.
    - Validate proposal structure and lifecycle.
    - Validate trusted application actor.
    - Independently verify intent and arguments.
    - Prepare an application-owned approval draft.

Governance:
    - No direct database writes.
    - No automatic approval.
    - No trust in MCP-generated approval credentials.
    - Viewer access is restricted.

Compatible with the ApprovalRegistry-based
AutomotiveCaseCreationService.
"""

import logging

from pydantic import ValidationError

from database.case_creation_schemas import (
    CaseCreationInput,
    CaseCreationResponse
)

from services.approval_schemas import (
    ActorContext
)

from services.case_creation_service import (
    AutomotiveCaseCreationService
)

from tools.tool_intent_guard import (
    AutomotiveToolIntentGuard
)


BRIDGE_VERSION = "1.1.0"

TOOL_NAME = "create_investigation_case"

AUTHORIZED_PREPARATION_ROLES = {
    "engineer",
    "reviewer"
}

logger = logging.getLogger(__name__)


# ==================================================
# 1. Case Proposal Bridge
# ==================================================

class CaseProposalBridge:

    def __init__(
        self,
        case_creation_service: AutomotiveCaseCreationService
    ):

        self.service = case_creation_service

        self.intent_guard = AutomotiveToolIntentGuard()


    # ==============================================
    # 2. Standard error response
    # ==============================================

    @staticmethod
    def error(
        code: str,
        message: str
    ) -> dict:

        return CaseCreationResponse(
            status="error",
            message=message,
            case_created=False,
            approval_required=False,
            error_code=code
        ).model_dump(mode="json")


    # ==============================================
    # 3. Prepare application-owned approval draft
    # ==============================================

    def prepare_review(
        self,
        proposal_result: dict,
        original_question: str,
        actor: ActorContext
    ) -> dict:

        try:

            # --------------------------------------
            # Step 1: Validate proposal structure
            # --------------------------------------

            if not isinstance(
                proposal_result,
                dict
            ):

                return self.error(
                    "INVALID_PROPOSAL_RESPONSE",
                    "Invalid MCP proposal response."
                )


            # --------------------------------------
            # Step 2: Validate proposal status
            # --------------------------------------

            if (
                proposal_result.get("status")
                != "proposal_ready"
            ):

                return self.error(
                    "PROPOSAL_NOT_READY",
                    "A valid MCP proposal is required."
                )


            # --------------------------------------
            # Step 3: Verify approval boundary
            # --------------------------------------

            if (
                proposal_result.get("case_created")
                is not False

                or proposal_result.get(
                    "approval_required"
                ) is not True
            ):

                return self.error(
                    "INVALID_PROPOSAL_STATE",
                    "Unexpected proposal state."
                )


            # --------------------------------------
            # Step 4: Validate trusted actor
            # --------------------------------------

            if not isinstance(
                actor,
                ActorContext
            ):

                return self.error(
                    "INVALID_ACTOR_CONTEXT",
                    "A trusted actor context is required."
                )

            if (
                actor.role
                not in AUTHORIZED_PREPARATION_ROLES
            ):

                return self.error(
                    "PREPARATION_NOT_AUTHORIZED",
                    "Actor is not authorized "
                    "to prepare investigations."
                )


            # --------------------------------------
            # Step 5: Validate original user request
            # --------------------------------------

            if (
                not isinstance(original_question, str)
                or not original_question.strip()
            ):

                return self.error(
                    "INVALID_ORIGINAL_QUESTION",
                    "Original user request is required."
                )


            # --------------------------------------
            # Step 6: Extract proposal
            # --------------------------------------

            proposal = proposal_result.get(
                "proposal"
            )

            if not isinstance(proposal, dict):

                return self.error(
                    "INVALID_PROPOSAL_CONTENT",
                    "Investigation proposal is missing "
                    "or invalid."
                )


            # --------------------------------------
            # Step 7: Validate engineering schema
            # --------------------------------------

            try:

                case = CaseCreationInput.model_validate(
                    proposal
                )

            except ValidationError:

                return self.error(
                    "INVALID_CASE_INPUT",
                    "Proposal failed engineering "
                    "schema validation."
                )

            arguments = case.model_dump(
                mode="json"
            )


            # --------------------------------------
            # Step 8: Independent intent validation
            # --------------------------------------

            validation = self.intent_guard.validate(
                original_question=original_question,
                tool_name=TOOL_NAME,
                arguments=arguments
            )

            if (
                not isinstance(validation, dict)
                or validation.get("allowed") is not True
            ):

                logger.warning(
                    "MCP proposal rejected by intent guard."
                )

                return self.error(
                    "PROPOSAL_INTENT_REJECTED",
                    "Proposal does not match "
                    "the original user request."
                )


            # --------------------------------------
            # Step 9: Prepare application-owned draft
            # --------------------------------------

            # IMPORTANT:
            #
            # The existing service uses:
            #
            #     prepare_case(case)
            #
            # It does not accept case_data or actor
            # keyword arguments.
            #
            # Actor authorization has already been
            # checked at the application boundary.
            #
            # The service performs its own:
            #   - Schema validation
            #   - Security validation
            #   - Duplicate detection
            #   - Draft creation
            #   - Approval registry registration

            result = self.service.prepare_case(
                arguments
            )


            # --------------------------------------
            # Step 10: Validate service response
            # --------------------------------------

            if not isinstance(result, dict):

                return self.error(
                    "INVALID_SERVICE_RESPONSE",
                    "Invalid case preparation response."
                )


            # --------------------------------------
            # Step 11: Prevent unexpected write outcome
            # --------------------------------------

            if (
                result.get("case_created") is True

                or result.get("status") == "created"

                or result.get("case_id") is not None
            ):

                logger.error(
                    "Unexpected write outcome "
                    "during proposal preparation."
                )

                return self.error(
                    "UNEXPECTED_WRITE_OUTCOME",
                    "Unexpected case creation outcome. "
                    "Manual database verification required."
                )


            # --------------------------------------
            # Step 12: Validate allowed lifecycle states
            # --------------------------------------

            allowed_statuses = {
                "approval_required",
                "duplicate_detected",
                "error"
            }

            if result.get("status") not in allowed_statuses:

                return self.error(
                    "UNEXPECTED_PREPARATION_STATUS",
                    "Unexpected case preparation status."
                )


            # --------------------------------------
            # Step 13: Validate final response schema
            # --------------------------------------

            response = CaseCreationResponse.model_validate(
                result
            )

            logger.info(
                "Application proposal preparation "
                "completed: status=%s",
                result.get("status")
            )

            return response.model_dump(
                mode="json"
            )


        # ==========================================
        # 4. Exception handling
        # ==========================================

        except ValidationError:

            logger.error(
                "Case proposal response "
                "schema validation failed."
            )

            return self.error(
                "RESPONSE_VALIDATION_FAILED",
                "Case preparation response failed "
                "schema validation."
            )

        except Exception as exc:

            logger.error(
                "Case proposal bridge failed: %s",
                type(exc).__name__
            )

            return self.error(
                "PROPOSAL_BRIDGE_FAILED",
                "Unable to prepare approval draft."
            )
