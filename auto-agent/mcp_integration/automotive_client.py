
"""
Client for Automotive MCP Server.

Supports:
- Starting the local MCP server
- Session initialization
- Tool discovery
- Tool invocation
- Session cleanup
"""

import os
import sys

from contextlib import asynccontextmanager
from datetime import timedelta

from mcp import ClientSession, StdioServerParameters

from mcp.client.stdio import stdio_client

from mcp_integration.mcp_config import (
    PROJECT_ROOT,
    SERVER_MODULE,
    MCP_READ_TIMEOUT_SECONDS
)


# ==================================================
# 1. Server process configuration
# ==================================================

def create_server_parameters():

    env = os.environ.copy()

    python_paths = [
        str(PROJECT_ROOT),
        str(PROJECT_ROOT / "rag")
    ]

    existing_path = env.get("PYTHONPATH")

    if existing_path:
        python_paths.append(existing_path)

    env["PYTHONPATH"] = os.pathsep.join(
        python_paths
    )

    env["PYTHONUNBUFFERED"] = "1"

    return StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            SERVER_MODULE
        ],
        cwd=str(PROJECT_ROOT),
        env=env
    )


# ==================================================
# 2. MCP session lifecycle
# ==================================================

@asynccontextmanager
async def open_mcp_session():

    server_parameters = create_server_parameters()

    async with stdio_client(
        server_parameters
    ) as (read_stream, write_stream):

        async with ClientSession(
            read_stream,
            write_stream,
            read_timeout_seconds=timedelta(
                seconds=MCP_READ_TIMEOUT_SECONDS
            )
        ) as session:

            initialization = await session.initialize()

            yield session, initialization


# ==================================================
# 3. Tool discovery
# ==================================================

async def discover_tools(session):

    response = await session.list_tools()

    tools = []

    for tool in response.tools:

        tools.append({
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.inputSchema
        })

    return tools


# ==================================================
# 4. Tool invocation
# ==================================================

async def invoke_tool(
    session,
    tool_name: str,
    arguments: dict
):

    response = await session.call_tool(
        tool_name,
        arguments=arguments
    )

    structured_content = getattr(
        response,
        "structuredContent",
        None
    )

    content = [
        item.model_dump(mode="json")
        for item in response.content
    ]

    return {
        "tool_name": tool_name,
        "mcp_error": response.isError,
        "structured_content": structured_content,
        "content": content
    }
