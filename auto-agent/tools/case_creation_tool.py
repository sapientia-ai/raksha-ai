"""LangChain preparation-only investigation tool."""
import logging
from langchain_core.tools import tool
from pydantic import ValidationError
from database.case_creation_schemas import CaseCreationInput, CaseCreationResponse
from tools.application_context import get_application_context

logger = logging.getLogger(__name__)
TOOL_VERSION = "1.1.0"

def _error(code, message):
    return CaseCreationResponse(status="error", message=message,
        case_created=False, approval_required=False,
        error_code=code).model_dump(mode="json")

@tool("create_investigation_case", args_schema=CaseCreationInput)
def create_investigation_case(**kwargs) -> dict:
    """Prepare a synthetic investigation draft for human review; never approve or write a case."""
    try:
        context = get_application_context()
    except Exception:
        return _error("APPLICATION_CONTEXT_REQUIRED", "Trusted application context required.")
    try:
        if context is None:
            return _error("APPLICATION_CONTEXT_REQUIRED", "Trusted application context required.")
        if context.actor.role not in {"engineer", "reviewer"}:
            return _error("PREPARATION_NOT_AUTHORIZED", "Actor cannot prepare cases.")
        case = CaseCreationInput.model_validate(kwargs)
        result = context.case_creation_service.prepare_case(case.model_dump(mode="json"))
        if (result.get("case_created") is not False or result.get("case_id") is not None
                or result.get("status") == "created"):
            return _error("UNEXPECTED_WRITE_OUTCOME", "Verify database state before retrying.")
        if result.get("status") not in {"approval_required", "duplicate_detected", "error"}:
            return _error("UNEXPECTED_PREPARATION_STATUS", "Unexpected preparation status.")
        payload = dict(result)
        payload.pop("service_version", None)
        return CaseCreationResponse.model_validate(payload).model_dump(mode="json")
    except ValidationError:
        logger.exception("Case schema validation failed")
        return _error("INVALID_CASE_INPUT", "Case schema validation failed.")
    except Exception:
        logger.exception("Case preparation failed")
        return _error("CASE_PREPARATION_FAILED", "Unable to prepare investigation draft.")
