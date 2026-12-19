
"""
LangChain MCP adapter for the Automotive
Engineering Issue Investigation Agent.

Version: 1.0.0
"""

from contextlib import asynccontextmanager
from typing import Any

from langchain_core.tools import BaseTool

from langchain_mcp_adapters.tools import (
    load_mcp_tools
)

from mcp_integration.automotive_client import (
    open_mcp_session
)


# ==================================================
# 1. Configuration
# ==================================================

ADAPTER_VERSION = "1.0.0"

ALLOWED_TOOLS = frozenset({
    "automotive_knowledge_search",
    "vehicle_issue_lookup"
})


# ==================================================
# 2. Adapter exception
# ==================================================

class MCPAdapterError(RuntimeError):
    """Controlled MCP adapter failure."""


# ==================================================
# 3. Automotive MCP adapter
# ==================================================

class AutomotiveMCPAdapter:

    def __init__(self):

        self._tools: dict[str, BaseTool] = {}

        self._initialized = False

    # ----------------------------------------------
    # Initialize LangChain tools
    # ----------------------------------------------

    async def initialize(self, session):

        if self._initialized:

            raise MCPAdapterError(
                "Adapter is already initialized."
            )

        discovered_tools = await load_mcp_tools(
            session
        )

        tool_names = [
            tool.name
            for tool in discovered_tools
        ]

        if len(tool_names) != len(set(tool_names)):

            raise MCPAdapterError(
                "Duplicate MCP tool names detected."
            )

        discovered_names = set(tool_names)

        missing_tools = (
            ALLOWED_TOOLS - discovered_names
        )

        unexpected_tools = (
            discovered_names - ALLOWED_TOOLS
        )

        if missing_tools or unexpected_tools:

            raise MCPAdapterError(
                "MCP tool discovery does not match "
                "the approved tool allowlist. "
                f"Missing: {sorted(missing_tools)}. "
                f"Unexpected: {sorted(unexpected_tools)}."
            )

        for tool in discovered_tools:

            if not isinstance(tool, BaseTool):

                raise MCPAdapterError(
                    "Discovered tool is not a "
                    "LangChain BaseTool."
                )

        self._tools = {
            tool.name: tool
            for tool in discovered_tools
        }

        self._initialized = True

        return self

    # ----------------------------------------------
    # Initialization guard
    # ----------------------------------------------

    def _ensure_initialized(self):

        if not self._initialized:

            raise MCPAdapterError(
                "MCP adapter is not initialized."
            )

    # ----------------------------------------------
    # Discover approved tools
    # ----------------------------------------------

    def get_tools(self) -> list[BaseTool]:

        self._ensure_initialized()

        return list(self._tools.values())

    # ----------------------------------------------
    # Retrieve a specific tool
    # ----------------------------------------------

    def get_tool(
        self,
        tool_name: str
    ) -> BaseTool:

        self._ensure_initialized()

        if tool_name not in ALLOWED_TOOLS:

            raise MCPAdapterError(
                "Requested tool is not approved."
            )

        tool = self._tools.get(tool_name)

        if tool is None:

            raise MCPAdapterError(
                "Requested tool is unavailable."
            )

        return tool

    # ----------------------------------------------
    # Return tool schema information
    # ----------------------------------------------

    def describe_tools(self) -> list[dict]:

        self._ensure_initialized()

        descriptions = []

        for tool in self.get_tools():

            schema = tool.args_schema

            if isinstance(schema, dict):

                input_schema = schema

            elif hasattr(
                schema,
                "model_json_schema"
            ):

                input_schema = (
                    schema.model_json_schema()
                )

            else:

                input_schema = (
                    tool.get_input_schema()
                    .model_json_schema()
                )

            descriptions.append({
                "name": tool.name,
                "description": tool.description,
                "tool_type": type(tool).__name__,
                "input_schema": input_schema
            })

        return descriptions

    # ----------------------------------------------
    # Controlled tool invocation
    # ----------------------------------------------

    async def invoke(
        self,
        tool_name: str,
        arguments: dict,
        original_question: str,
        config: dict | None = None
    ) -> Any:

        self._ensure_initialized()

        if not isinstance(arguments, dict):

            raise MCPAdapterError(
                "Tool arguments must be a dictionary."
            )

        if (
            not isinstance(original_question, str)
            or not original_question.strip()
        ):

            raise MCPAdapterError(
                "Original user question is required."
            )

        tool = self.get_tool(tool_name)

        # Copy arguments to avoid modifying
        # the caller's original dictionary.

        safe_arguments = dict(arguments)

        # Prevent model-generated arguments from
        # replacing the original user question.

        if "original_question" in safe_arguments:

            if (
                safe_arguments["original_question"]
                != original_question
            ):

                raise MCPAdapterError(
                    "Original question modification "
                    "is not permitted."
                )

        safe_arguments["original_question"] = (
            original_question
        )

        # Existing MCP server performs additional
        # schema and intent validation.

        return await tool.ainvoke(
            safe_arguments,
            config=config
        )

    # ----------------------------------------------
    # Adapter metadata
    # ----------------------------------------------

    def get_metadata(self) -> dict:

        return {
            "adapter_version": ADAPTER_VERSION,
            "initialized": self._initialized,
            "transport": "stdio",
            "integration": "langchain_mcp_adapters",
            "tool_count": len(self._tools),
            "tool_names": sorted(self._tools),
            "session_mode": "persistent_context",
            "regulatory_compliance_verified": False
        }

    # ----------------------------------------------
    # Clear adapter state
    # ----------------------------------------------

    def close(self):

        self._tools.clear()

        self._initialized = False


# ==================================================
# 4. Managed adapter session
# ==================================================

@asynccontextmanager
async def open_automotive_adapter():

    adapter = AutomotiveMCPAdapter()

    # Reuse existing MCP session implementation.

    async with open_mcp_session() as (
        session,
        initialization
    ):

        try:

            await adapter.initialize(session)

            yield adapter

        finally:

            adapter.close()
