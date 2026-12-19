
"""
MCP smoke test.

Validates:
- Server startup
- Session initialization
- Tool discovery
- Local issue lookup
- MCP tool response

No LLM-based tool selection is involved.
"""

import asyncio
import json
import time

from mcp_integration.automotive_client import (
    open_mcp_session,
    discover_tools,
    invoke_tool
)

from mcp_integration.mcp_config import (
    EXPECTED_TOOLS,
    EVALUATION_DIR
)


OUTPUT_FILE = (
    EVALUATION_DIR
    / "mcp_smoke_test_report.json"
)


async def main():

    start_time = time.perf_counter()

    report = {
        "initialization_passed": False,
        "tool_discovery_passed": False,
        "discovered_tools": [],
        "local_lookup_passed": False,
        "local_lookup_result": None,
        "total_latency_ms": None
    }

    print("=" * 65)
    print("AUTOMOTIVE MCP SMOKE TEST")
    print("=" * 65)

    async with open_mcp_session() as (
        session,
        initialization
    ):

        # ------------------------------------------
        # Test 1: Session initialization
        # ------------------------------------------

        report["initialization_passed"] = True

        report["initialization"] = (
            initialization.model_dump(mode="json")
        )

        print("\n[PASS] MCP session initialized")

        # ------------------------------------------
        # Test 2: Tool discovery
        # ------------------------------------------

        tools = await discover_tools(session)

        tool_names = {
            tool["name"]
            for tool in tools
        }

        report["discovered_tools"] = tools

        report["tool_discovery_passed"] = (
            tool_names == EXPECTED_TOOLS
        )

        print("\nDiscovered tools:")

        for tool in tools:

            print(f" - {tool['name']}")

        if not report["tool_discovery_passed"]:

            raise RuntimeError(
                "Unexpected MCP tool registry."
            )

        print("\n[PASS] Tool discovery")

        # ------------------------------------------
        # Test 3: Local vehicle issue lookup
        # ------------------------------------------

        arguments = {
            "source": "local",
            "original_question": (
                "Find local investigation INV-001."
            ),
            "local_query": {
                "case_id": "INV-001"
            }
        }

        lookup_start = time.perf_counter()

        response = await invoke_tool(
            session,
            "vehicle_issue_lookup",
            arguments
        )

        lookup_latency = (
            time.perf_counter() - lookup_start
        ) * 1000

        report["local_lookup_result"] = response

        report["local_lookup_latency_ms"] = round(
            lookup_latency,
            3
        )

        payload = response["structured_content"]

        # Compatibility with text-based MCP results.
        if not isinstance(payload, dict):

            for item in response["content"]:

                if item.get("type") == "text":

                    try:
                        payload = json.loads(
                            item["text"]
                        )
                        break

                    except (
                        json.JSONDecodeError,
                        KeyError
                    ):
                        continue

        payload = (
            payload
            if isinstance(payload, dict)
            else {}
        )

        result = payload.get("result") or {}

        local_data = result.get("local") or {}

        records = local_data.get("results") or []

        expected_case_found = any(
            record.get("case_id") == "INV-001"
            for record in records
            if isinstance(record, dict)
        )

        report["local_lookup_passed"] = (
            not response["mcp_error"]
            and payload.get("execution_status")
                == "completed"
            and result.get("status") == "success"
            and expected_case_found
        )

        print("\nLocal lookup response:")

        print(
            json.dumps(
                response,
                indent=2,
                ensure_ascii=False
            )
        )

        print(
            "\nLocal lookup:",
            "PASS"
            if report["local_lookup_passed"]
            else "FAIL"
        )

    # ----------------------------------------------
    # Final report
    # ----------------------------------------------

    report["total_latency_ms"] = round(
        (time.perf_counter() - start_time) * 1000,
        3
    )

    report["all_tests_passed"] = all([
        report["initialization_passed"],
        report["tool_discovery_passed"],
        report["local_lookup_passed"]
    ])

    EVALUATION_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT_FILE.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print("MCP TEST SUMMARY")
    print("=" * 65)

    print(
        "Initialization:",
        report["initialization_passed"]
    )

    print(
        "Tool discovery:",
        report["tool_discovery_passed"]
    )

    print(
        "Local lookup:",
        report["local_lookup_passed"]
    )

    print(
        "Overall:",
        "PASS"
        if report["all_tests_passed"]
        else "FAIL"
    )

    print("Report saved:", OUTPUT_FILE)

    if not report["all_tests_passed"]:

        raise SystemExit(1)


if __name__ == "__main__":

    asyncio.run(main())
