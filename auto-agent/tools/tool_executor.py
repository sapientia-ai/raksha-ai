
"""
Controlled execution of LLM-generated tool calls.

Project:
    Automotive Engineering Issue Investigation Agent

Responsibilities:
    - Tool allowlist enforcement
    - Argument type validation
    - User intent validation
    - Pydantic argument validation
    - Controlled tool invocation
    - Error handling
    - ToolMessage construction
    - Execution latency measurement
"""

import json
import time
import logging

from langchain_core.messages import ToolMessage

from pydantic import ValidationError

from tools.tool_registry import (
    get_tool,
    is_tool_allowed
)

from tools.tool_intent_guard import (
    AutomotiveToolIntentGuard
)


logger = logging.getLogger(__name__)

EXECUTOR_VERSION = "1.1.1"


# ==========================================
# 1. FAILURE RESPONSE
# ==========================================

def failure_result(
    error_code: str,
    message: str
) -> dict:

    return {
        "status": "error",
        "error_code": error_code,
        "message": message
    }


# ==========================================
# 2. TOOL EXECUTOR
# ==========================================

class AutomotiveToolExecutor:

    def __init__(self):

        self.intent_guard = (
            AutomotiveToolIntentGuard()
        )


    # ======================================
    # 3. EXECUTE TOOL CALL
    # ======================================

    def execute(
        self,
        tool_call: dict,
        original_question: str
    ) -> dict:

        start = time.perf_counter()

        if not isinstance(tool_call, dict):

            raise ValueError(
                "Tool call must be a dictionary."
            )

        name = tool_call.get("name")

        arguments = tool_call.get("args")

        call_id = tool_call.get("id")


        # ----------------------------------
        # STEP 1: VALIDATE CALL ID
        # ----------------------------------

        if (
            not isinstance(call_id, str)
            or not call_id.strip()
        ):

            raise ValueError(
                "Tool call ID is required."
            )


        # ----------------------------------
        # STEP 2: CHECK TOOL ALLOWLIST
        # ----------------------------------

        if (
            not isinstance(name, str)
            or not is_tool_allowed(name)
        ):

            return self.finalize(
                tool_call=tool_call,

                result=failure_result(
                    "TOOL_NOT_ALLOWED",
                    "Requested tool is not approved."
                ),

                execution_status="rejected",

                start=start
            )


        # ----------------------------------
        # STEP 3: VALIDATE ARGUMENT TYPE
        # ----------------------------------

        if not isinstance(arguments, dict):

            return self.finalize(
                tool_call=tool_call,

                result=failure_result(
                    "INVALID_ARGUMENTS",
                    "Tool arguments must be an object."
                ),

                execution_status="rejected",

                start=start
            )


        # ----------------------------------
        # STEP 4: VALIDATE ORIGINAL QUESTION
        # ----------------------------------

        if (
            not isinstance(original_question, str)
            or not original_question.strip()
        ):

            return self.finalize(
                tool_call=tool_call,

                result=failure_result(
                    "INVALID_ORIGINAL_QUESTION",
                    "Original user question is required."
                ),

                execution_status="rejected",

                start=start
            )


        # ----------------------------------
        # STEP 5: VALIDATE TOOL INTENT
        # ----------------------------------

        intent_start = time.perf_counter()

        try:

            intent_report = self.intent_guard.validate(
                original_question=original_question,
                tool_name=name,
                arguments=arguments
            )

            if not isinstance(intent_report, dict):

                raise TypeError(
                    "Invalid intent validation report."
                )

        except Exception as error:

            logger.error(
                "Intent validation failed: %s",
                type(error).__name__
            )

            intent_validation_ms = (
                time.perf_counter() - intent_start
            ) * 1000

            return self.finalize(
                tool_call=tool_call,

                result=failure_result(
                    "INTENT_VALIDATION_ERROR",
                    "Tool intent could not be validated."
                ),

                execution_status="failed",

                start=start,

                intent_report={
                    "allowed": False,
                    "issues": [
                        "INTENT_VALIDATION_ERROR"
                    ]
                },

                intent_validation_ms=intent_validation_ms
            )


        intent_validation_ms = (
            time.perf_counter() - intent_start
        ) * 1000


        # ----------------------------------
        # STEP 6: REJECT INTENT MISMATCH
        # ----------------------------------

        if intent_report.get("allowed") is not True:

            logger.warning(
                "Tool intent rejected: %s",
                name
            )

            return self.finalize(
                tool_call=tool_call,

                result=failure_result(
                    "TOOL_INTENT_REJECTED",

                    "The requested tool action "
                    "does not match the supported "
                    "user request."
                ),

                execution_status="rejected",

                start=start,

                intent_report=intent_report,

                intent_validation_ms=intent_validation_ms
            )


        # ----------------------------------
        # STEP 7: GET REGISTERED TOOL
        # ----------------------------------

        registered_tool = get_tool(name)


        # ----------------------------------
        # STEP 8: EXECUTE APPROVED TOOL
        # ----------------------------------

        try:

            # LangChain validates arguments using
            # the registered Pydantic args_schema
            # before invoking the tool function.

            result = registered_tool.invoke(
                arguments
            )

            if not isinstance(result, dict):

                raise TypeError(
                    "Unexpected tool response type."
                )

            execution_status = "completed"


        except ValidationError:

            result = failure_result(
                "ARGUMENT_VALIDATION_FAILED",

                "Tool arguments failed validation."
            )

            execution_status = "rejected"


        except Exception as error:

            logger.error(
                "Tool execution failed: %s",
                type(error).__name__
            )

            result = failure_result(
                "TOOL_EXECUTION_FAILED",

                "The requested tool could not complete."
            )

            execution_status = "failed"


        # ----------------------------------
        # STEP 9: FINALIZE EXECUTION
        # ----------------------------------

        return self.finalize(
            tool_call=tool_call,

            result=result,

            execution_status=execution_status,

            start=start,

            intent_report=intent_report,

            intent_validation_ms=intent_validation_ms
        )


    # ======================================
    # 4. BUILD TOOL MESSAGE
    # ======================================

    def finalize(
        self,
        tool_call: dict,
        result: dict,
        execution_status: str,
        start: float,
        intent_report: dict | None = None,
        intent_validation_ms: float = 0.0
    ) -> dict:

        # Convert the tool result into a JSON
        # message that LangChain can associate
        # with the original LLM tool call.

        message = ToolMessage(
            content=json.dumps(
                result,
                ensure_ascii=False
            ),

            tool_call_id=tool_call["id"],

            status=(
                "success"
                if execution_status == "completed"
                else "error"
            )
        )


        return {
            "executor_version": EXECUTOR_VERSION,

            "tool_name": tool_call.get("name"),

            "tool_call_id": tool_call["id"],

            "execution_status": execution_status,

            "intent_validation": intent_report,

            "intent_validation_ms": (
                intent_validation_ms
            ),

            "result": result,

            "tool_message": message,

            "execution_ms": (
                time.perf_counter() - start
            ) * 1000
        }
