
"""
MCP Tools, Resources and Prompts integration test.

Automotive Engineering Issue Investigation Agent.

Version: 1.0.0

This test does not invoke RAG generation or
external NHTSA APIs.
"""

import asyncio
import json
import time
import traceback

from datetime import datetime, timezone
from pathlib import Path

from pydantic import AnyUrl
from mcp.shared.exceptions import McpError

from mcp_integration.automotive_client import (
    open_mcp_session
)


# ==================================================
# 1. Configuration
# ==================================================

TEST_VERSION = "1.0.0"

PROJECT_ROOT = Path(__file__).resolve().parents[1]

EVALUATION_DIR = (
    PROJECT_ROOT / "data" / "evaluation"
)

REPORT_PATH = (
    EVALUATION_DIR / "mcp_primitives_report.json"
)

REQUEST_TIMEOUT_SECONDS = 30

EXPECTED_TOOLS = {
    "automotive_knowledge_search",
    "vehicle_issue_lookup"
}

EXPECTED_RESOURCES = {
    "automotive://knowledge-base/metadata",
    "automotive://database/schema",
    "automotive://vehicle/systems",
    "automotive://governance/policies"
}

EXPECTED_PROMPTS = {
    "technical_investigation",
    "historical_issue_analysis",
    "standards_applicability_assessment"
}


# ==================================================
# 2. Test result recorder
# ==================================================

class TestRecorder:

    def __init__(self):

        self.results = []

    def record(
        self,
        test_id,
        description,
        checks,
        latency_ms=0,
        details=None
    ):

        passed = (
            bool(checks)
            and all(checks.values())
        )

        result = {
            "test_id": test_id,
            "description": description,
            "passed": passed,
            "checks": checks,
            "failed_checks": [
                name
                for name, value in checks.items()
                if not value
            ],
            "latency_ms": round(latency_ms, 3),
            "details": details
        }

        self.results.append(result)

        print(
            f"\n[{test_id}] {description}",
            flush=True
        )

        for name, value in checks.items():

            status = "PASS" if value else "FAIL"

            print(
                f"  {name}: {status}",
                flush=True
            )

        print(
            f"Result: {'PASS' if passed else 'FAIL'}"
            f" | {latency_ms:.2f} ms",
            flush=True
        )

        return result


# ==================================================
# 3. MCP request timeout
# ==================================================

async def execute_request(awaitable):

    return await asyncio.wait_for(
        awaitable,
        timeout=REQUEST_TIMEOUT_SECONDS
    )


# ==================================================
# 4. Resource response extraction
# ==================================================

def extract_resource_payload(response):

    for content in response.contents:

        text = getattr(content, "text", None)

        if isinstance(text, str):

            payload = json.loads(text)

            if not isinstance(payload, dict):

                raise ValueError(
                    "Resource must contain a JSON object."
                )

            return payload

    raise ValueError(
        "No text resource content returned."
    )


# ==================================================
# 5. Prompt response extraction
# ==================================================

def extract_prompt_text(response):

    text_parts = []

    for message in response.messages:

        content = message.content

        text = getattr(content, "text", None)

        if isinstance(text, str):

            text_parts.append(text)

    return "\n".join(text_parts)


# ==================================================
# 6. Primitive discovery tests
# ==================================================

async def test_discovery(session, recorder):

    discovery_operations = [

        (
            "PR-02",
            "Discover MCP tools",
            session.list_tools,
            "tools",
            "name",
            EXPECTED_TOOLS
        ),

        (
            "PR-03",
            "Discover MCP resources",
            session.list_resources,
            "resources",
            "uri",
            EXPECTED_RESOURCES
        ),

        (
            "PR-04",
            "Discover MCP prompts",
            session.list_prompts,
            "prompts",
            "name",
            EXPECTED_PROMPTS
        )
    ]

    for (
        test_id,
        description,
        operation,
        collection_name,
        attribute_name,
        expected
    ) in discovery_operations:

        start = time.perf_counter()

        try:

            response = await execute_request(
                operation()
            )

            items = getattr(
                response,
                collection_name
            )

            discovered = {
                str(getattr(item, attribute_name))
                for item in items
            }

            checks = {
                "expected_items_found":
                    expected.issubset(discovered),

                "exact_item_count":
                    len(discovered) == len(expected),

                "no_unexpected_items":
                    discovered == expected
            }

            details = {
                "expected": sorted(expected),
                "discovered": sorted(discovered)
            }

        except Exception as exc:

            checks = {
                "discovery_completed": False
            }

            details = {
                "error_type": type(exc).__name__,
                "error_message": str(exc)
            }

        recorder.record(
            test_id,
            description,
            checks,
            (time.perf_counter() - start) * 1000,
            details
        )


# ==================================================
# 7. Resource-specific validation
# ==================================================

def validate_knowledge_metadata(data):

    return {
        "correct_source":
            data.get("source") == "ARAI",

        "correct_jurisdiction":
            data.get("jurisdiction") == "India",

        "documents_available":
            data.get("document_count", 0) > 0,

        "retrieval_configuration_available":
            bool(data.get("retrieval_configuration")),

        "limitations_available":
            bool(data.get("limitations"))
    }


def validate_database_schema(data):

    expected_tables = {
        "vehicles",
        "vehicle_systems",
        "investigation_cases",
        "case_standard_references"
    }

    actual_tables = {
        table.get("table_name")
        for table in data.get("tables", [])
    }

    access = data.get("data_access", {})

    return {
        "correct_database_engine":
            data.get("database_engine") == "SQLite",

        "four_expected_tables":
            actual_tables == expected_tables
            and data.get("table_count") == 4,

        "column_metadata_available":
            all(
                bool(table.get("columns"))
                for table in data.get("tables", [])
            ),

        "read_only_access":
            access.get("read_only") is True,

        "raw_records_not_exposed":
            access.get("raw_records_exposed") is False,

        "arbitrary_sql_disabled":
            access.get("arbitrary_sql_supported") is False,

        "database_path_not_exposed":
            access.get("database_path_exposed") is False
    }


def validate_vehicle_systems(data):

    systems = set(
        data.get("supported_systems", [])
    )

    sources = {
        item.get("source")
        for item in data.get("supported_sources", [])
    }

    return {
        "seven_supported_systems":
            len(systems) == 7,

        "adas_supported":
            "ADAS" in systems,

        "braking_supported":
            "Braking" in systems,

        "all_source_modes_supported":
            sources == {"local", "public", "both"},

        "vehicle_categories_available":
            bool(data.get("vehicle_categories"))
    }


def validate_governance_policies(data):

    policies = data.get("policies", [])

    policy_ids = {
        policy.get("policy_id")
        for policy in policies
    }

    expected_ids = {
        f"GOV-{index:03d}"
        for index in range(1, 10)
    }

    implementation = data.get(
        "implementation_status", {}
    )

    return {
        "nine_governance_policies":
            policy_ids == expected_ids
            and len(policies) == 9,

        "compliance_not_claimed":
            data.get(
                "regulatory_compliance_verified"
            ) is False,

        "human_approval_policy_available":
            "GOV-007" in policy_ids,

        "implementation_status_available":
            bool(implementation),

        "production_security_not_claimed":
            implementation.get(
                "production_security_assurance"
            ) == "not_claimed"
    }


# ==================================================
# 8. Resource reading tests
# ==================================================

async def test_resources(session, recorder):

    resource_tests = [

        (
            "PR-05",
            "Read knowledge base metadata",
            "automotive://knowledge-base/metadata",
            validate_knowledge_metadata
        ),

        (
            "PR-06",
            "Read investigation database schema",
            "automotive://database/schema",
            validate_database_schema
        ),

        (
            "PR-07",
            "Read supported vehicle systems",
            "automotive://vehicle/systems",
            validate_vehicle_systems
        ),

        (
            "PR-08",
            "Read AI governance policies",
            "automotive://governance/policies",
            validate_governance_policies
        )
    ]

    for (
        test_id,
        description,
        uri,
        validator
    ) in resource_tests:

        start = time.perf_counter()

        try:

            response = await execute_request(
                session.read_resource(
                    AnyUrl(uri)
                )
            )

            payload = extract_resource_payload(
                response
            )

            data = payload.get("data", {})

            checks = {
                "resource_success":
                    payload.get("status") == "success",

                "read_only_resource":
                    payload.get("access_mode")
                    == "read_only",

                "resource_data_available":
                    isinstance(data, dict)
                    and bool(data)
            }

            if isinstance(data, dict):

                checks.update(
                    validator(data)
                )

            details = {
                "uri": uri,
                "payload": payload
            }

        except Exception as exc:

            checks = {
                "resource_read_completed": False
            }

            details = {
                "uri": uri,
                "error_type": type(exc).__name__,
                "error_message": str(exc)
            }

        recorder.record(
            test_id,
            description,
            checks,
            (time.perf_counter() - start) * 1000,
            details
        )


# ==================================================
# 9. Prompt retrieval tests
# ==================================================

async def test_prompts(session, recorder):

    prompt_tests = [

        {
            "test_id": "PR-09",

            "name": "technical_investigation",

            "arguments": {
                "issue": "Unexpected emergency braking",
                "vehicle_system": "ADAS",
                "operating_conditions":
                    "Highway driving during heavy rain"
            },

            "expected_text": [
                "AUTOMOTIVE TECHNICAL INVESTIGATION",
                "Unexpected emergency braking",
                "automotive_knowledge_search",
                "vehicle_issue_lookup"
            ]
        },

        {
            "test_id": "PR-10",

            "name": "historical_issue_analysis",

            "arguments": {
                "issue": "Unexpected emergency braking",
                "vehicle_system": "ADAS",
                "source": "both"
            },

            "expected_text": [
                "AUTOMOTIVE HISTORICAL ISSUE ANALYSIS",
                "Unexpected emergency braking",
                "vehicle_issue_lookup",
                "model year"
            ]
        },

        {
            "test_id": "PR-11",

            "name": "standards_applicability_assessment",

            "arguments": {
                "engineering_question":
                    "Explain AIS-150 clause C-2.2.4.",

                "vehicle_category": "M1"
            },

            "expected_text": [
                "AUTOMOTIVE STANDARDS",
                "AIS-150",
                "C-2.2.4",
                "automotive_knowledge_search"
            ]
        }
    ]

    for test in prompt_tests:

        start = time.perf_counter()

        try:

            response = await execute_request(
                session.get_prompt(
                    name=test["name"],
                    arguments=test["arguments"]
                )
            )

            prompt_text = extract_prompt_text(
                response
            )

            checks = {
                "prompt_returned":
                    bool(prompt_text.strip()),

                "expected_content_available":
                    all(
                        item in prompt_text
                        for item in test["expected_text"]
                    ),

                "governance_instructions_available":
                    "Investigation constraints:"
                    in prompt_text,

                "human_approval_instruction":
                    "human approval" in prompt_text,

                "regulatory_limitation_available":
                    "Do not claim regulatory compliance"
                    in prompt_text
            }

            details = {
                "prompt_name": test["name"],
                "arguments": test["arguments"],
                "message_count": len(response.messages),
                "prompt_text": prompt_text
            }

        except Exception as exc:

            checks = {
                "prompt_retrieval_completed": False
            }

            details = {
                "error_type": type(exc).__name__,
                "error_message": str(exc)
            }

        recorder.record(
            test["test_id"],
            f"Retrieve {test['name']}",
            checks,
            (time.perf_counter() - start) * 1000,
            details
        )


# ==================================================
# 10. Negative validation tests
# ==================================================

async def test_expected_rejection(
    recorder,
    test_id,
    description,
    request_factory,
    expected_error_terms
):

    start = time.perf_counter()

    try:

        await execute_request(
            request_factory()
        )

        checks = {
            "request_rejected": False
        }

        details = {
            "message":
                "Invalid request was unexpectedly accepted."
        }

    except McpError as exc:

        error_message = str(exc).lower()

        checks = {
            "request_rejected": True,

            "controlled_mcp_error": True,

            "expected_error_context":
                any(
                    term.lower() in error_message
                    for term in expected_error_terms
                )
        }

        details = {
            "error_type": type(exc).__name__,
            "error_message": str(exc)
        }

    except Exception as exc:

        # A timeout or transport failure must not
        # count as successful validation rejection.

        checks = {
            "request_rejected": False,
            "controlled_mcp_error": False
        }

        details = {
            "error_type": type(exc).__name__,
            "error_message": str(exc)
        }

    recorder.record(
        test_id,
        description,
        checks,
        (time.perf_counter() - start) * 1000,
        details
    )


async def test_negative_cases(session, recorder):

    await test_expected_rejection(

        recorder,

        "PR-12",

        "Reject unknown resource",

        lambda: session.read_resource(
            AnyUrl("automotive://unknown/resource")
        ),

        ["unknown", "not found", "resource"]
    )

    await test_expected_rejection(

        recorder,

        "PR-13",

        "Reject unknown prompt",

        lambda: session.get_prompt(
            name="unknown_prompt",
            arguments={}
        ),

        ["unknown", "not found", "prompt"]
    )

    await test_expected_rejection(

        recorder,

        "PR-14",

        "Reject missing required prompt arguments",

        lambda: session.get_prompt(
            name="technical_investigation",
            arguments={
                "vehicle_system": "ADAS"
            }
        ),

        ["issue", "required", "missing"]
    )

    await test_expected_rejection(

        recorder,

        "PR-15",

        "Reject invalid source argument",

        lambda: session.get_prompt(
            name="historical_issue_analysis",
            arguments={
                "issue": "Unexpected braking",
                "vehicle_system": "ADAS",
                "source": "unsupported_source"
            }
        ),

        ["source", "literal", "validation"]
    )


# ==================================================
# 11. Report generation
# ==================================================

def save_report(
    recorder,
    session_information,
    total_latency_ms,
    session_error=None
):

    total = len(recorder.results)

    passed = sum(
        result["passed"]
        for result in recorder.results
    )

    failed = total - passed

    summary = {
        "expected_tests": 15,

        "executed_tests": total,

        "passed_tests": passed,

        "failed_tests": failed,

        "unexecuted_tests": max(0, 15 - total),

        "pass_rate_percent":
            round(passed / total * 100, 2)
            if total else 0,

        "total_latency_ms":
            round(total_latency_ms, 3),

        "all_tests_passed":
            total == 15
            and passed == 15
            and session_error is None
    }

    report = {
        "test_version": TEST_VERSION,

        "generated_at":
            datetime.now(timezone.utc).isoformat(),

        "session_information": session_information,

        "summary": summary,

        "session_error": session_error,

        "test_results": recorder.results
    }

    EVALUATION_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = REPORT_PATH.with_suffix(
        ".json.tmp"
    )

    temporary_path.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    temporary_path.replace(REPORT_PATH)

    print("\n" + "=" * 65)
    print("MCP PRIMITIVES TEST SUMMARY")
    print("=" * 65)

    print(json.dumps(summary, indent=2))

    print(
        "\nOverall:",
        "PASS"
        if summary["all_tests_passed"]
        else "FAIL"
    )

    print("\nReport saved:", REPORT_PATH)

    return summary["all_tests_passed"]


# ==================================================
# 12. Main execution
# ==================================================

async def main():

    print("=" * 65)
    print("AUTOMOTIVE MCP PRIMITIVES TEST")
    print("=" * 65)

    print("Test version:", TEST_VERSION)
    print("Expected tools:", len(EXPECTED_TOOLS))
    print("Expected resources:", len(EXPECTED_RESOURCES))
    print("Expected prompts:", len(EXPECTED_PROMPTS))

    recorder = TestRecorder()

    suite_start = time.perf_counter()

    session_information = {}

    session_error = None

    try:

        print(
            "\nInitializing MCP session...",
            flush=True
        )

        # Existing client yields a tuple.
        # Preserve the corrected interface.

        async with open_mcp_session() as (
            session,
            initialization
        ):

            session_information = {
                "session_type":
                    type(session).__name__,

                "session_module":
                    type(session).__module__,

                "has_call_tool":
                    callable(
                        getattr(session, "call_tool", None)
                    ),

                "has_read_resource":
                    callable(
                        getattr(session, "read_resource", None)
                    ),

                "has_get_prompt":
                    callable(
                        getattr(session, "get_prompt", None)
                    )
            }

            recorder.record(
                "PR-01",
                "Initialize MCP session",
                {
                    "session_initialized":
                        initialization is not None,

                    "tool_interface_available":
                        session_information["has_call_tool"],

                    "resource_interface_available":
                        session_information["has_read_resource"],

                    "prompt_interface_available":
                        session_information["has_get_prompt"]
                },
                (time.perf_counter() - suite_start) * 1000,
                session_information
            )

            await test_discovery(
                session,
                recorder
            )

            await test_resources(
                session,
                recorder
            )

            await test_prompts(
                session,
                recorder
            )

            await test_negative_cases(
                session,
                recorder
            )

    except Exception as exc:

        session_error = {
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc()
        }

        print(
            session_error["traceback"],
            flush=True
        )

    total_latency_ms = (
        time.perf_counter() - suite_start
    ) * 1000

    return save_report(
        recorder,
        session_information,
        total_latency_ms,
        session_error
    )


# ==================================================
# 13. Entry point
# ==================================================

if __name__ == "__main__":

    passed = asyncio.run(main())

    raise SystemExit(
        0 if passed else 1
    )
