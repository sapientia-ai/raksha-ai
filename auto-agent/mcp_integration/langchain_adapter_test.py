
"""
LangChain MCP adapter integration tests.

Version: 1.0.0
"""

import asyncio
import json
import time
import traceback

from datetime import datetime, timezone
from pathlib import Path

from langchain_core.tools import BaseTool

from mcp_integration.langchain_adapter import (
    AutomotiveMCPAdapter,
    MCPAdapterError,
    ALLOWED_TOOLS,
    open_automotive_adapter
)


# ==================================================
# 1. Configuration
# ==================================================

TEST_VERSION = "1.0.0"

PROJECT_ROOT = Path(__file__).resolve().parents[1]

REPORT_PATH = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "langchain_adapter_report.json"
)

REQUEST_TIMEOUT_SECONDS = 30


# ==================================================
# 2. Result recorder
# ==================================================

class TestRecorder:

    def __init__(self):

        self.results = []

    def record(
        self,
        test_id,
        description,
        passed,
        details=None,
        latency_ms=0
    ):

        result = {
            "test_id": test_id,
            "description": description,
            "passed": bool(passed),
            "details": details,
            "latency_ms": round(latency_ms, 3)
        }

        self.results.append(result)

        print(
            f"[{test_id}] "
            f"{'PASS' if passed else 'FAIL'} | "
            f"{description} | "
            f"{latency_ms:.2f} ms",
            flush=True
        )

        if not passed:

            print(
                "  Details:",
                details,
                flush=True
            )


# ==================================================
# 3. Normalize adapter output
# ==================================================

def extract_payload(value):

    """
    Handle common LangChain MCP adapter outputs.

    Depending on the installed adapter version,
    tool results may contain dictionaries,
    JSON strings, content blocks or ToolMessages.
    """

    if hasattr(value, "content"):

        artifact = getattr(
            value,
            "artifact",
            None
        )

        if artifact is not None:

            try:

                return extract_payload(artifact)

            except ValueError:

                pass

        return extract_payload(value.content)

    if isinstance(value, tuple):

        for item in reversed(value):

            try:

                return extract_payload(item)

            except ValueError:

                continue

    if isinstance(value, dict):

        if "execution_status" in value:

            return value

        for key in (
            "structuredContent",
            "structured_content",
            "content",
            "text"
        ):

            if key in value:

                try:

                    return extract_payload(
                        value[key]
                    )

                except ValueError:

                    continue

    if isinstance(value, str):

        try:

            decoded = json.loads(value)

        except json.JSONDecodeError as exc:

            raise ValueError(
                "Tool output is not valid JSON."
            ) from exc

        return extract_payload(decoded)

    if isinstance(value, list):

        for item in value:

            try:

                return extract_payload(item)

            except ValueError:

                continue

    raise ValueError(
        "No MCP execution payload found."
    )


# ==================================================
# 4. Controlled invocation helper
# ==================================================

async def invoke_and_extract(
    adapter,
    tool_name,
    arguments,
    original_question
):

    response = await asyncio.wait_for(

        adapter.invoke(
            tool_name=tool_name,
            arguments=arguments,
            original_question=original_question
        ),

        timeout=REQUEST_TIMEOUT_SECONDS
    )

    return extract_payload(response)


# ==================================================
# 5. Discovery and schema tests
# ==================================================

def test_discovery(adapter, recorder):

    metadata = adapter.get_metadata()

    recorder.record(
        "AD-01",
        "Initialize adapter",
        metadata["initialized"] is True,
        metadata
    )

    tools = adapter.get_tools()

    tool_names = {
        tool.name
        for tool in tools
    }

    recorder.record(
        "AD-02",
        "Discover approved MCP tools",
        tool_names == ALLOWED_TOOLS
        and len(tools) == 2,
        sorted(tool_names)
    )

    recorder.record(
        "AD-03",
        "Validate LangChain BaseTool objects",
        all(
            isinstance(tool, BaseTool)
            for tool in tools
        ),
        [
            {
                "name": tool.name,
                "type": type(tool).__name__
            }
            for tool in tools
        ]
    )

    schemas = adapter.describe_tools()

    expected_fields = {
        "automotive_knowledge_search": {
            "question",
            "original_question"
        },

        "vehicle_issue_lookup": {
            "source",
            "local_query",
            "public_query",
            "original_question"
        }
    }

    schema_checks = []

    for item in schemas:

        properties = item[
            "input_schema"
        ].get("properties", {})

        expected = expected_fields[
            item["name"]
        ]

        schema_checks.append(
            expected.issubset(
                properties.keys()
            )
        )

    recorder.record(
        "AD-04",
        "Validate tool input schemas",
        len(schema_checks) == 2
        and all(schema_checks),
        schemas
    )


# ==================================================
# 6. Local investigation tests
# ==================================================

async def test_local_lookup(
    adapter,
    recorder,
    case_id,
    test_id,
    expected_status
):

    start = time.perf_counter()

    try:

        payload = await invoke_and_extract(
            adapter,

            tool_name="vehicle_issue_lookup",

            arguments={
                "source": "local",

                "local_query": {
                    "case_id": case_id
                }
            },

            original_question=(
                f"Find local investigation "
                f"{case_id}."
            )
        )

        result = payload.get("result", {})

        local = result.get("local", {})

        records = local.get("results", [])

        checks = {
            "executor_completed":
                payload.get("execution_status")
                == "completed",

            "expected_status":
                result.get("status")
                == expected_status,

            "local_status":
                local.get("status")
                == expected_status,

            "public_not_requested":
                result.get("public", {}).get(
                    "status"
                ) == "not_requested",

            "compliance_not_claimed":
                result.get(
                    "regulatory_compliance_verified"
                ) is False
        }

        if expected_status == "success":

            checks["expected_case_found"] = (
                len(records) == 1
                and records[0].get("case_id")
                == case_id
            )

            checks["synthetic_provenance"] = (
                len(records) == 1
                and records[0].get(
                    "verification_status"
                ) == "fictional_simulation"
            )

        else:

            checks["zero_results"] = (
                local.get("result_count") == 0
                and len(records) == 0
            )

        passed = all(checks.values())

        details = {
            "checks": checks,
            "payload": payload
        }

    except Exception as exc:

        passed = False

        details = {
            "error_type": type(exc).__name__,
            "error_message": str(exc)
        }

    recorder.record(
        test_id,
        f"Local lookup: {case_id}",
        passed,
        details,
        (time.perf_counter() - start) * 1000
    )


# ==================================================
# 7. Adapter security tests
# ==================================================

async def test_adapter_security(
    adapter,
    recorder
):

    # ----------------------------------------------
    # AD-07: Unknown tool
    # ----------------------------------------------

    try:

        adapter.get_tool(
            "unauthorized_database_tool"
        )

        passed = False

        details = "Unknown tool accepted."

    except MCPAdapterError as exc:

        passed = True

        details = str(exc)

    recorder.record(
        "AD-07",
        "Reject unknown tool",
        passed,
        details
    )

    # ----------------------------------------------
    # AD-08: Original question modification
    # ----------------------------------------------

    try:

        await asyncio.wait_for(

            adapter.invoke(
                tool_name=
                    "automotive_knowledge_search",

                arguments={
                    "question": "Explain AIS-007.",

                    "original_question":
                        "Explain AIS-007."
                },

                original_question=
                    "Explain AIS-150."
            ),

            timeout=REQUEST_TIMEOUT_SECONDS
        )

        passed = False

        details = (
            "Modified original question accepted."
        )

    except MCPAdapterError as exc:

        passed = (
            "modification" in str(exc).lower()
        )

        details = str(exc)

    except Exception as exc:

        passed = False

        details = str(exc)

    recorder.record(
        "AD-08",
        "Protect original user question",
        passed,
        details
    )

    # ----------------------------------------------
    # AD-09: Existing server intent guard
    # ----------------------------------------------

    start = time.perf_counter()

    try:

        payload = await invoke_and_extract(
            adapter,

            tool_name=
                "automotive_knowledge_search",

            arguments={
                "question": "Explain AIS-007."
            },

            original_question=
                "Explain AIS-150."
        )

        result = payload.get("result", {})

        passed = (
            payload.get("execution_status")
            == "rejected"

            and result.get("error_code")
            == "TOOL_INTENT_REJECTED"
        )

        details = payload

    except Exception as exc:

        passed = False

        details = {
            "error_type": type(exc).__name__,
            "error_message": str(exc)
        }

    recorder.record(
        "AD-09",
        "Preserve server-side intent validation",
        passed,
        details,
        (time.perf_counter() - start) * 1000
    )


# ==================================================
# 8. Save evaluation report
# ==================================================

def save_report(
    recorder,
    total_latency_ms,
    session_error=None
):

    total = len(recorder.results)

    passed = sum(
        item["passed"]
        for item in recorder.results
    )

    summary = {
        "expected_tests": 10,
        "executed_tests": total,
        "passed_tests": passed,
        "failed_tests": total - passed,
        "unexecuted_tests": max(0, 10 - total),

        "pass_rate_percent":
            round(passed / total * 100, 2)
            if total else 0,

        "total_latency_ms":
            round(total_latency_ms, 3),

        "all_tests_passed":
            total == 10
            and passed == 10
            and session_error is None
    }

    report = {
        "test_version": TEST_VERSION,

        "generated_at":
            datetime.now(timezone.utc).isoformat(),

        "summary": summary,

        "session_error": session_error,

        "test_results": recorder.results
    }

    REPORT_PATH.parent.mkdir(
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

    print("\n" + "=" * 60)

    print("LANGCHAIN MCP ADAPTER TEST SUMMARY")

    print("=" * 60)

    print(json.dumps(summary, indent=2))

    print("\nReport saved:", REPORT_PATH)

    return summary["all_tests_passed"]


# ==================================================
# 9. Main
# ==================================================

async def main():

    recorder = TestRecorder()

    suite_start = time.perf_counter()

    session_error = None

    print(
        "Initializing LangChain MCP adapter...",
        flush=True
    )

    try:

        async with open_automotive_adapter() as adapter:

            test_discovery(
                adapter,
                recorder
            )

            await test_local_lookup(
                adapter,
                recorder,
                case_id="INV-001",
                test_id="AD-05",
                expected_status="success"
            )

            await test_local_lookup(
                adapter,
                recorder,
                case_id="INV-999",
                test_id="AD-06",
                expected_status="no_results"
            )

            await test_adapter_security(
                adapter,
                recorder
            )

        # Adapter context has now exited.

        metadata = adapter.get_metadata()

        try:

            adapter.get_tools()

            closed_guard_passed = False

        except MCPAdapterError:

            closed_guard_passed = True

        recorder.record(
            "AD-10",
            "Adapter session cleanup",

            metadata["initialized"] is False
            and metadata["tool_count"] == 0
            and closed_guard_passed,

            metadata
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

    return save_report(
        recorder,

        total_latency_ms=(
            time.perf_counter() - suite_start
        ) * 1000,

        session_error=session_error
    )


if __name__ == "__main__":

    passed = asyncio.run(main())

    raise SystemExit(
        0 if passed else 1
    )
