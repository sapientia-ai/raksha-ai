
"""
Central allowlist of automotive investigation tools.

Version: 1.2.0
"""

from tools.knowledge_search_tool import (
    automotive_knowledge_search
)

from tools.vehicle_issue_tool import (
    vehicle_issue_lookup
)

from tools.case_creation_tool import (
    create_investigation_case
)


REGISTRY_VERSION = "1.2.0"


REGISTERED_TOOLS = [

    automotive_knowledge_search,

    vehicle_issue_lookup,

    create_investigation_case
]


TOOL_REGISTRY = {

    tool.name: tool

    for tool in REGISTERED_TOOLS
}


def get_tools():

    return list(REGISTERED_TOOLS)


def get_tool(tool_name: str):

    return TOOL_REGISTRY.get(tool_name)


def is_tool_allowed(tool_name: str) -> bool:

    return tool_name in TOOL_REGISTRY
