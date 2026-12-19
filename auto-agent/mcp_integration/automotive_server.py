
"""
Automotive Engineering Issue Investigation MCP Server.

Version: 1.1.0
Transport: stdio

Tools:
    1. automotive_knowledge_search
    2. vehicle_issue_lookup
    3. create_investigation_case

Resources:
    1. Knowledge base metadata
    2. Database schema
    3. Vehicle systems
    4. Governance policies

Prompts:
    1. Technical investigation
    2. Historical issue analysis
    3. Standards applicability assessment

Governance:
    - Central tool allowlist
    - Intent validation
    - Structured argument validation
    - Restricted case preparation
    - No MCP approval or database write tool
"""

import sys
import logging
import contextlib

from typing import Literal
from uuid import uuid4

from mcp.server.fastmcp import FastMCP


# ==================================================
# 1. Logging configuration
# ==================================================

# MCP stdio uses stdout for JSON-RPC communication.
# Application logs must be directed to stderr.

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
    stream=sys.stderr
)

logger = logging.getLogger(
    "automotive_mcp_server"
)


# ==================================================
# 2. Application imports
# ==================================================

# Protect MCP stdout from dependency import messages.

with contextlib.redirect_stdout(sys.stderr):

    from mcp_integration.mcp_config import (
        SERVER_NAME,
        SERVER_VERSION,
        TRANSPORT
    )

    from tools.tool_executor import (
        AutomotiveToolExecutor
    )

    from database.repository_schemas import (
        IssueSearchInput
    )

    from integrations.nhtsa_schemas import (
        NHTSAComplaintSearchInput
    )

    from database.case_creation_schemas import (
        CaseCreationInput
    )

    from mcp_integration.case_creation_handler import (
        MCPCaseCreationHandler
    )

    from mcp_integration.automotive_resources import (
        register_resources
    )

    from mcp_integration.automotive_prompts import (
        register_prompts
    )


# ==================================================
# 3. MCP server initialization
# ==================================================

mcp = FastMCP(
    SERVER_NAME
)


# ==================================================
# 4. Backend initialization
# ==================================================

with contextlib.redirect_stdout(sys.stderr):

    executor = AutomotiveToolExecutor()

    case_creation_handler = MCPCaseCreationHandler(
        executor=executor
    )


# ==================================================
# 5. Shared tool execution helper
# ==================================================

def execute_registered_tool(
    tool_name: str,
    arguments: dict,
    original_question: str
) -> dict:
    """
    Execute a registered LangChain tool through
    the controlled automotive tool executor.

    All tool calls pass through the existing
    allowlist, argument validation and intent guard.
    """

    tool_call_id = f"mcp-{uuid4().hex}"

    tool_call = {
        "name": tool_name,
        "args": arguments,
        "id": tool_call_id,
        "type": "tool_call"
    }

    try:

        logger.info(
            "Executing MCP tool: %s",
            tool_name
        )

        with contextlib.redirect_stdout(sys.stderr):

            execution = executor.execute(
                tool_call=tool_call,
                original_question=original_question
            )

        response = {
            "server_version": SERVER_VERSION,

            "tool_name": tool_name,

            "tool_call_id": tool_call_id,

            "execution_status": execution.get(
                "execution_status",
                "error"
            ),

            "execution_ms": execution.get(
                "execution_ms",
                0.0
            ),

            "result": execution.get(
                "result",
                {
                    "status": "error",
                    "error_code": "MISSING_TOOL_RESULT",
                    "message": (
                        "Tool execution returned "
                        "no result."
                    )
                }
            )
        }

        logger.info(
            "MCP tool completed: %s | status=%s",
            tool_name,
            response["execution_status"]
        )

        return response

    except Exception as exc:

        # Avoid logging raw user input or tool arguments.

        logger.error(
            "MCP tool execution failed: %s | type=%s",
            tool_name,
            type(exc).__name__
        )

        return {
            "server_version": SERVER_VERSION,

            "tool_name": tool_name,

            "tool_call_id": tool_call_id,

            "execution_status": "error",

            "execution_ms": 0.0,

            "result": {
                "status": "error",

                "error_code": "MCP_TOOL_EXECUTION_FAILED",

                "message": (
                    "Unable to execute the requested tool."
                )
            }
        }


# ==================================================
# 6. MCP Tool 1 — Automotive Knowledge Search
# ==================================================

@mcp.tool()
def automotive_knowledge_search(
    question: str,
    original_question: str
) -> dict:
    """
    Search automotive engineering standards and
    technical requirements using the validated
    automotive RAG pipeline.

    Supports:
        - ARAI Automotive Industry Standards
        - AIS standard identifiers
        - Technical clauses
        - Vehicle category requirements
        - Engineering test procedures
        - Automotive safety requirements

    The response includes evidence citations and
    validation status where available.

    This tool cannot certify regulatory compliance.

    Args:
        question:
            Automotive engineering knowledge question.

        original_question:
            Original user request supplied by
            the trusted application.
    """

    arguments = {
        "question": question
    }

    return execute_registered_tool(
        tool_name="automotive_knowledge_search",
        arguments=arguments,
        original_question=original_question
    )


# ==================================================
# 7. MCP Tool 2 — Vehicle Issue Lookup
# ==================================================

@mcp.tool()
def vehicle_issue_lookup(
    source: Literal["local", "public", "both"],
    original_question: str,
    local_query: IssueSearchInput | None = None,
    public_query: NHTSAComplaintSearchInput | None = None
) -> dict:
    """
    Search historical automotive engineering issues
    and public vehicle complaints.

    Available sources:

        local:
            Synthetic automotive investigations
            stored in the local SQLite database.

        public:
            Public NHTSA consumer complaints.

        both:
            Search both local investigations and
            public NHTSA complaints.

    For local searches, provide local_query.

    For public searches, provide public_query
    containing make, model and model_year.

    For combined searches, provide both queries.

    Public complaints are unverified consumer
    reports and must not be treated as confirmed
    engineering defects or root causes.

    This is a read-only tool.

    Args:
        source:
            Data source selection.

        original_question:
            Original user request supplied by
            the trusted application.

        local_query:
            Structured local investigation filters.

        public_query:
            Structured NHTSA complaint filters.
    """

    arguments = {
        "source": source
    }

    # Include only explicitly supplied query objects.
    # Avoid generating empty query objects for
    # sources that were not requested.

    if local_query is not None:

        arguments["local_query"] = (
            local_query.model_dump(
                mode="json",
                exclude_none=True
            )
        )

    if public_query is not None:

        arguments["public_query"] = (
            public_query.model_dump(
                mode="json",
                exclude_none=True
            )
        )

    return execute_registered_tool(
        tool_name="vehicle_issue_lookup",
        arguments=arguments,
        original_question=original_question
    )


# ==================================================
# 8. MCP Tool 3 — Investigation Case Preparation
# ==================================================

@mcp.tool()
def create_investigation_case(
    case: CaseCreationInput,
    original_question: str
) -> dict:
    """
    Prepare a new synthetic automotive engineering
    investigation proposal.

    Use this tool only when the user explicitly
    requests creation or registration of a new
    investigation.

    Required information:
        - Synthetic vehicle make and model
        - Model year
        - Vehicle category
        - Vehicle system
        - Component
        - Issue title
        - Issue description
        - Operating conditions
        - Severity

    Optional:
        - Candidate automotive standard references

    Do not invent missing engineering information.
    Request clarification when details are missing.

    Processing:
        1. Structured schema validation
        2. Intent and argument grounding
        3. Privacy and security validation
        4. Duplicate investigation detection
        5. Validated proposal generation

    This tool does NOT create a persistent
    investigation record.

    The trusted application must independently
    prepare a review draft and obtain human
    approval before database insertion.

    Args:
        case:
            Structured investigation case details.

        original_question:
            Original user request supplied by
            the trusted application.
    """

    try:

        logger.info(
            "Preparing MCP investigation proposal."
        )

        with contextlib.redirect_stdout(sys.stderr):

            result = case_creation_handler.prepare(
                case_data=case.model_dump(
                    mode="json"
                ),
                original_question=original_question
            )

        logger.info(
            "Case proposal status: %s",
            result.get("status", "unknown")
        )

        return result

    except Exception as exc:

        logger.error(
            "MCP case preparation failed: type=%s",
            type(exc).__name__
        )

        return {
            "server_version": SERVER_VERSION,

            "status": "error",

            "case_created": False,

            "approval_required": False,

            "proposal": None,

            "error_code": "MCP_CASE_TOOL_FAILED",

            "message": (
                "Unable to prepare the investigation "
                "proposal."
            ),

            "regulatory_compliance_verified": False
        }


# ==================================================
# 9. Register MCP resources
# ==================================================

with contextlib.redirect_stdout(sys.stderr):

    register_resources(mcp)


# ==================================================
# 10. Register MCP prompts
# ==================================================

with contextlib.redirect_stdout(sys.stderr):

    register_prompts(mcp)


# ==================================================
# 11. Server entry point
# ==================================================

def main():

    logger.info(
        "Starting MCP server: %s",
        SERVER_NAME
    )

    logger.info(
        "Server version: %s",
        SERVER_VERSION
    )

    logger.info(
        "Transport: %s",
        TRANSPORT
    )

    logger.info(
        "Registered tools: "
        "automotive_knowledge_search, "
        "vehicle_issue_lookup, "
        "create_investigation_case"
    )

    mcp.run(
        transport=TRANSPORT
    )


if __name__ == "__main__":

    main()
