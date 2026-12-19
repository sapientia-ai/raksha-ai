
"""
Read-only LangChain tool for automotive
investigation and public complaint retrieval.
"""

from langchain_core.tools import tool

from services.investigation_service import (
    UnifiedInvestigationService
)

from tools.tool_schemas import (
    VehicleIssueLookupInput
)

from tools.vehicle_issue_projection import (
    project_tool_response
)


TOOL_VERSION = "1.0.0"


@tool(
    "vehicle_issue_lookup",
    args_schema=VehicleIssueLookupInput
)
def vehicle_issue_lookup(
    source: str,
    local_query=None,
    public_query=None
) -> dict:
    """
    Search historical automotive investigations
    and public vehicle complaints.

    Use this tool for reported vehicle issues,
    investigation case IDs, historical failures,
    unresolved cases and NHTSA complaints.

    Use source='local' for local investigations.

    Use source='public' for NHTSA complaints.
    Public searches require an explicitly supplied
    vehicle make, model and model year.

    Use source='both' only when the user requests
    both local and public evidence.

    Never invent missing vehicle details.
    Never submit synthetic vehicles to NHTSA.

    Do not use this tool for regulatory requirements,
    AIS clause explanations or case creation.

    Public complaints are unverified evidence,
    not confirmed engineering root causes.
    """

    try:

        request = VehicleIssueLookupInput(

            source=source,

            local_query=local_query,

            public_query=public_query
        )

        with UnifiedInvestigationService() as service:

            response = service.search(
                request.model_dump()
            )

        projected = project_tool_response(
            response
        )

        projected["tool_version"] = TOOL_VERSION

        return projected

    except Exception:

        return {

            "tool_version": TOOL_VERSION,

            "status": "error",

            "error_code": (
                "VEHICLE_ISSUE_LOOKUP_FAILED"
            ),

            "message": (
                "Vehicle issue retrieval "
                "could not be completed."
            )
        }
