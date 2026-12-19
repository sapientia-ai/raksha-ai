
"""
MCP case preparation handler.

Version: 1.0.0

Produces a validated proposal only.
Never authorizes or performs database writes.
"""
from services.approval_registry import ApprovalRegistry
from uuid import uuid4

from database.case_creation_schemas import (
    CaseCreationInput
)

from services.approval_schemas import ActorContext

from services.case_creation_service import (
    AutomotiveCaseCreationService
)

from tools.application_context import (
    bind_application_context
)

from tools.tool_executor import (
    AutomotiveToolExecutor
)
from services.approval_registry import ApprovalRegistry

HANDLER_VERSION = "1.0.0"

TOOL_NAME = "create_investigation_case"
def create_proposal_service():
    """
    Create an isolated MCP preparation service.

    The registry requires a non-empty reviewer set.
    The internal reviewer is not exposed through MCP.

    This service is used only for proposal preparation.
    """

    registry = ApprovalRegistry(
        authorized_reviewers={
            "MCP_INTERNAL_REVIEWER"
        },
        expiry_seconds=900
    )

    return AutomotiveCaseCreationService(
        approval_registry=registry
    )
class MCPCaseCreationHandler:

    def __init__(
        self,
        executor=None,
        service_factory=None
    ):

        self.executor = (
            executor
            if executor is not None
            else AutomotiveToolExecutor()
        )

        self.service_factory = (
            service_factory
            if service_factory is not None
            else create_proposal_service
        )

    @staticmethod
    def error(error_code, message):

        return {
            "handler_version": HANDLER_VERSION,
            "status": "error",
            "case_created": False,
            "approval_required": False,
            "proposal": None,
            "error_code": error_code,
            "message": message,
            "regulatory_compliance_verified": False
        }

    def prepare(
        self,
        case_data: dict,
        original_question: str
    ) -> dict:

        try:

            case = CaseCreationInput.model_validate(
                case_data
            )

            # Temporary, restricted server identity.
            # Cannot approve an investigation.

            actor = ActorContext(
                actor_id="MCP-PROPOSAL-SERVICE",
                session_id=f"MCP-{uuid4().hex}",
                role="engineer"
            )

            # Temporary service instance.
            # Its draft is not used for approval.

            service = self.service_factory()

            tool_call = {
                "name": TOOL_NAME,
                "args": case.model_dump(mode="json"),
                "id": f"mcp-{uuid4().hex}",
                "type": "tool_call"
            }

            with bind_application_context(
                actor,
                service
            ):

                execution = self.executor.execute(
                    tool_call=tool_call,
                    original_question=original_question
                )

            result = execution.get("result")

            if not isinstance(result, dict):

                return self.error(
                    "INVALID_EXECUTOR_RESPONSE",
                    "Invalid tool execution response."
                )

            if (
                result.get("case_created")
                or result.get("case_id") is not None
                or result.get("status") == "created"
            ):

                return self.error(
                    "UNEXPECTED_WRITE_OUTCOME",
                    "Unexpected write outcome. "
                    "Manual reconciliation required."
                )

            if execution.get(
                "execution_status"
            ) != "completed":

                return self.error(
                    result.get(
                        "error_code",
                        "TOOL_EXECUTION_REJECTED"
                    ),
                    "Case preparation was blocked."
                )

            status = result.get("status")

            if status == "duplicate_detected":

                return {
                    "handler_version": HANDLER_VERSION,
                    "status": "duplicate_detected",
                    "case_created": False,
                    "approval_required": False,
                    "proposal": None,
                    "duplicate_cases": result.get(
                        "duplicate_cases", []
                    ),
                    "message": (
                        "Potential duplicate "
                        "investigation detected."
                    ),
                    "regulatory_compliance_verified": False
                }

            if status == "error":

                return self.error(
                    result.get(
                        "error_code",
                        "CASE_PREPARATION_FAILED"
                    ),
                    "Unable to prepare investigation."
                )

            if status != "approval_required":

                return self.error(
                    "UNEXPECTED_PREPARATION_STATUS",
                    "Invalid preparation outcome."
                )

            draft = result.get("draft")

            if not isinstance(draft, dict):

                return self.error(
                    "MISSING_PREPARATION_DRAFT",
                    "Preparation draft unavailable."
                )

            proposal = CaseCreationInput.model_validate(
                draft["case"]
            )

            if (
                proposal.model_dump(mode="json")
                != case.model_dump(mode="json")
            ):

                return self.error(
                    "PROPOSAL_CONTENT_MISMATCH",
                    "Proposal content was modified."
                )

            # Do not return server draft_id,
            # draft_hash or approval records.

            return {
                "handler_version": HANDLER_VERSION,
                "status": "proposal_ready",
                "case_created": False,
                "approval_required": True,
                "proposal": proposal.model_dump(
                    mode="json"
                ),
                "message": (
                    "Investigation proposal prepared. "
                    "The trusted application must "
                    "prepare a review draft and "
                    "obtain human approval."
                ),
                "regulatory_compliance_verified": False,
                "limitations": [
                    "No database write performed.",
                    "Proposal is not an approval token.",
                    "Engineering information is "
                    "user-reported and unverified."
                ]
            }

        except Exception:

            return self.error(
                "MCP_CASE_PREPARATION_FAILED",
                "Unable to prepare investigation proposal."
            )
