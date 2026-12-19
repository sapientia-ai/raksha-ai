"""Application-owned proposal preparation; no approval or database writes."""
import logging
from pydantic import ValidationError
from database.case_creation_schemas import CaseCreationInput, CaseCreationResponse
from services.approval_schemas import ActorContext
from services.case_creation_service import AutomotiveCaseCreationService
from tools.tool_intent_guard import AutomotiveToolIntentGuard

BRIDGE_VERSION = "1.1.1"
logger = logging.getLogger(__name__)

class CaseProposalBridge:
    def __init__(self, case_creation_service: AutomotiveCaseCreationService):
        self.service = case_creation_service
        self.intent_guard = AutomotiveToolIntentGuard()

    @staticmethod
    def error(code: str, message: str) -> dict:
        return CaseCreationResponse(status="error", message=message,
            case_created=False, approval_required=False,
            error_code=code).model_dump(mode="json")

    def prepare_review(self, proposal_result: dict, original_question: str,
                       actor: ActorContext) -> dict:
        try:
            if not isinstance(proposal_result, dict):
                return self.error("INVALID_PROPOSAL_RESPONSE", "Invalid proposal.")
            if proposal_result.get("status") != "proposal_ready":
                return self.error("PROPOSAL_NOT_READY", "A ready proposal is required.")
            if (proposal_result.get("case_created") is not False or
                proposal_result.get("approval_required") is not True):
                return self.error("INVALID_PROPOSAL_STATE", "Invalid proposal state.")
            if not isinstance(actor, ActorContext):
                return self.error("INVALID_ACTOR_CONTEXT", "Trusted actor required.")
            if actor.role not in {"engineer", "reviewer"}:
                return self.error("PREPARATION_NOT_AUTHORIZED", "Actor cannot prepare cases.")
            case = CaseCreationInput.model_validate(proposal_result.get("proposal"))
            arguments = case.model_dump(mode="json")
            report = self.intent_guard.validate(original_question=original_question,
                tool_name="create_investigation_case", arguments=arguments)
            if report.get("allowed") is not True:
                return self.error("PROPOSAL_INTENT_REJECTED", "Proposal does not match request.")
            result = self.service.prepare_case(arguments)
            if not isinstance(result, dict):
                return self.error("INVALID_SERVICE_RESPONSE", "Invalid service response.")
            if (result.get("case_created") is not False or
                result.get("case_id") is not None or result.get("status") == "created"):
                return self.error("UNEXPECTED_WRITE_OUTCOME", "Verify database state before retrying.")
            if result.get("status") not in {"approval_required", "duplicate_detected", "error"}:
                return self.error("UNEXPECTED_PREPARATION_STATUS", "Unexpected preparation status.")
            payload = dict(result)
            payload.pop("service_version", None)
            return CaseCreationResponse.model_validate(payload).model_dump(mode="json")
        except ValidationError:
            logger.exception("Proposal schema validation failed")
            return self.error("RESPONSE_VALIDATION_FAILED", "Proposal schema validation failed.")
        except Exception:
            logger.exception("Proposal bridge failed")
            return self.error("PROPOSAL_BRIDGE_FAILED", "Unable to prepare approval draft.")
