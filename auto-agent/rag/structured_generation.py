
"""
Provider-independent structured automotive RAG.

Pipeline:
    Query
    -> Advanced retrieval
    -> Evidence context
    -> Structured prompt
    -> Structured LLM
    -> Pydantic validation
    -> Evaluation result
"""

from performance_timing import timed, timed_call

import time
import logging

from langchain_core.language_models.chat_models import (
    BaseChatModel
)

from response_schema import (
    AutomotiveRAGResponse,
    ResponseStatus,
    SCHEMA_VERSION
)

from context_builder import build_context

from structured_prompts import (
    build_structured_prompt,
    STRUCTURED_PROMPT_VERSION
)

from llm_config import get_llm_metadata


logger = logging.getLogger(__name__)


# ==========================================
# 1. STRUCTURED LLM FACTORY
# ==========================================

def create_structured_llm(
    llm: BaseChatModel
):

    implementation = type(llm).__name__

    logger.info(
        "Creating structured LLM: %s",
        implementation
    )

    if implementation == "ChatOllama":

        structured_llm = llm.with_structured_output(
            AutomotiveRAGResponse,
            method="json_schema",
            include_raw=True
        )

    elif implementation == "ChatOpenAI":

        structured_llm = llm.with_structured_output(
            AutomotiveRAGResponse,
            method="json_schema",
            include_raw=True
        )

    elif implementation == "ChatGoogleGenerativeAI":

        structured_llm = llm.with_structured_output(
            AutomotiveRAGResponse,
            include_raw=True
        )

    else:

        raise ValueError(
            "Unsupported structured LLM implementation: "
            f"{implementation}"
        )

    logger.info(
        "Structured LLM initialized successfully"
    )

    return structured_llm


# ==========================================
# 2. DETERMINISTIC ABSTENTION RESPONSE
# ==========================================

def create_insufficient_evidence_response(
    evidence_status: str
) -> AutomotiveRAGResponse:

    if evidence_status == "no_results":

        limitation = (
            "No matching documents were retrieved "
            "from the automotive knowledge base."
        )

    else:

        limitation = (
            "Retrieved documents did not satisfy "
            "the evidence relevance requirements."
        )

    return AutomotiveRAGResponse(
        status=ResponseStatus.INSUFFICIENT_EVIDENCE,

        summary=(
            "The available automotive knowledge "
            "base does not contain sufficient "
            "relevant evidence to answer this question."
        ),

        applicable_standards=[],

        technical_claims=[],

        limitations=[limitation],

        clarification_questions=[],

        recommended_next_steps=[]
    )


# ==========================================
# 3. STRUCTURED GENERATION ENGINE
# ==========================================

class AutomotiveStructuredGenerator:

    def __init__(
        self,
        retriever,
        llm: BaseChatModel
    ):

        self.retriever = retriever

        self.llm = llm

        self.structured_llm = create_structured_llm(
            llm
        )


    @timed('structured.generate')
    def generate(
        self,
        question: str
    ) -> dict:

        question = question.strip()

        if not question:

            raise ValueError(
                "Question cannot be empty"
            )

        total_start = time.perf_counter()


        # ----------------------------------
        # STEP 1: RETRIEVAL
        # ----------------------------------

        retrieval_start = time.perf_counter()

        documents = timed_call('retrieval', self.retriever.invoke, 
            question
        )

        retrieval_ms = (
            time.perf_counter() - retrieval_start
        ) * 1000


        # ----------------------------------
        # STEP 2: EVIDENCE CONTEXT
        # ----------------------------------

        context_start = time.perf_counter()

        evidence = timed_call('context', build_context, documents)

        context_ms = (
            time.perf_counter() - context_start
        ) * 1000


        # Common application-controlled fields.

        result = {
            "question": question,

            "schema_version": SCHEMA_VERSION,

            "prompt_version": (
                STRUCTURED_PROMPT_VERSION
            ),

            "generation_method": (
                "langchain_structured_output"
            ),

            "evidence_status": evidence["status"],

            "retrieved_documents": len(documents),

            "citations": evidence["citations"],

            "generation_context": evidence["context"],

            "context_statistics": (
                evidence["statistics"]
            ),

            "retrieval_ms": retrieval_ms,

            "context_ms": context_ms,

            "prompt_ms": 0.0,

            "generation_ms": 0.0,

            "schema_validation_passed": False,

            "evidence_validation_status": (
                "not_performed"
            ),

            "structured_response": None,

            "raw_response": None,

            "parsing_error": None,

            "llm_called": False,

            "provider": None,

            "model": None,

            "finish_reason": None,

            "token_usage": None,

            "provider_statistics": {}
        }


        # ----------------------------------
        # STEP 3: EVIDENCE GUARD
        # ----------------------------------

        if evidence["status"] != "evidence_available":

            parsed_response = (
                create_insufficient_evidence_response(
                    evidence["status"]
                )
            )

            result.update(
                {
                    "status": evidence["status"],

                    "answer_status": (
                        parsed_response.status.value
                    ),

                    "schema_validation_passed": True,

                    "structured_response": (
                        parsed_response.model_dump(
                            mode="json"
                        )
                    ),

                    "evidence_validation_status": (
                        "not_applicable"
                    ),

                    "total_ms": (
                        time.perf_counter() - total_start
                    ) * 1000
                }
            )

            return result


        # ----------------------------------
        # STEP 4: STRUCTURED PROMPT
        # ----------------------------------

        prompt_start = time.perf_counter()

        prompt_value = build_structured_prompt(
            question=question,
            context=evidence["context"]
        )

        result["prompt_ms"] = (
            time.perf_counter() - prompt_start
        ) * 1000


        # ----------------------------------
        # STEP 5: STRUCTURED LLM INVOCATION
        # ----------------------------------

        generation_start = time.perf_counter()

        result["llm_called"] = True

        try:

            output = timed_call('ollama.structured.invoke', self.structured_llm.invoke, 
                prompt_value
            )

        except Exception as error:

            result.update(
                {
                    "status": "generation_error",

                    "answer_status": None,

                    "error_type": type(error).__name__,

                    "generation_ms": (
                        time.perf_counter()
                        - generation_start
                    ) * 1000,

                    "total_ms": (
                        time.perf_counter()
                        - total_start
                    ) * 1000
                }
            )

            logger.error(
                "Structured invocation failed: %s",
                type(error).__name__
            )

            return result

        result["generation_ms"] = (
            time.perf_counter() - generation_start
        ) * 1000


        # ----------------------------------
        # STEP 6: EXTRACT STRUCTURED OUTPUT
        # ----------------------------------

        raw_response = output.get("raw")

        parsed_response = output.get("parsed")

        parsing_error = output.get("parsing_error")


        # Preserve original model output and metadata.

        if raw_response is not None:

            result["raw_response"] = (
                raw_response.content
            )

            result.update(
                get_llm_metadata(
                    self.llm,
                    raw_response
                )
            )


        # ----------------------------------
        # STEP 7: CHECK FINISH REASON
        # ----------------------------------

        finish_reason = result.get("finish_reason")

        normalized_reason = (
            str(finish_reason)
            .lower()
            .split(".")[-1]
        )

        if normalized_reason in {
            "length",
            "max_tokens"
        }:

            result["status"] = "generation_truncated"

        elif normalized_reason in {
            "content_filter",
            "safety",
            "blocked"
        }:

            result["status"] = "generation_blocked"

        elif parsing_error is not None:

            result["status"] = "schema_validation_failed"

        elif parsed_response is None:

            result["status"] = "empty_structured_response"

        else:

            result["status"] = (
                "structured_generated_unvalidated"
            )


        # ----------------------------------
        # STEP 8: PYDANTIC VALIDATION
        # ----------------------------------

        result["answer_status"] = None

        if parsing_error is not None:

            result["parsing_error"] = str(
                parsing_error
            )

        if (
            result["status"]
            == "structured_generated_unvalidated"
        ):

            try:

                if not isinstance(
                    parsed_response,
                    AutomotiveRAGResponse
                ):

                    parsed_response = (
                        AutomotiveRAGResponse.model_validate(
                            parsed_response
                        )
                    )

                result["structured_response"] = (
                    parsed_response.model_dump(
                        mode="json"
                    )
                )

                result["answer_status"] = (
                    parsed_response.status.value
                )

                result["schema_validation_passed"] = True

            except Exception as error:

                result["status"] = (
                    "schema_validation_failed"
                )

                result["parsing_error"] = str(error)


        # ----------------------------------
        # STEP 9: EXECUTION STATISTICS
        # ----------------------------------

        result["total_ms"] = (
            time.perf_counter() - total_start
        ) * 1000

        return result
