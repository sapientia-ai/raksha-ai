
"""Configuration for Automotive MCP integration."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

SERVER_NAME = "automotive-investigation-server"

SERVER_VERSION = "1.0.0"

TRANSPORT = "stdio"

SERVER_MODULE = (
    "mcp_integration.automotive_server"
)

SERVER_SCRIPT = (
    PROJECT_ROOT
    / "mcp_integration"
    / "automotive_server.py"
)

EVALUATION_DIR = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
)

MCP_READ_TIMEOUT_SECONDS = 600

SERVER_VERSION = "1.1.0"

EXPECTED_TOOLS = {
    "automotive_knowledge_search",
    "vehicle_issue_lookup",
    "create_investigation_case"
}