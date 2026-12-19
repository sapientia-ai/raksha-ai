
"""
End-to-end automotive RAG generation test.

Project:
    Automotive Engineering Issue Investigation Agent

Supported LLM providers:
    - Ollama (default)
    - OpenAI
    - Google Gemini

Pipeline:
    Query
    -> Advanced Retrieval
    -> Context Builder
    -> Prompt Construction
    -> LLM Generation
    -> Evaluation Logging
"""

import json
import time
import logging

from pathlib import Path
from datetime import datetime, timezone

from langchain_core.language_models.chat_models import (
    BaseChatModel
)

from llm_config import (
    create_llm,
    get_llm_metadata
)

from langchain_retriever import create_retriever
from context_builder import build_context
from prompts import build_prompt, PROMPT_VERSION


logger = logging.getLogger(__name__)


# ==========================================
# 1. CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = (
    PROJECT_ROOT / "data" / "evaluation"
)

OUTPUT_FILE = (
    OUTPUT_DIR / "llm_generation_results.jsonl"
)


# ==========================================
# 2. NORMALIZE LLM RESPONSE CONTENT
# ==========================================

def extract_answer(response) -> str:

    content = response.content

    # Most models return a string.

    if isinstance(content, str):
        return content.strip()

    # Some providers return content blocks.

    if isinstance(content, list):

        text_blocks = []

        for block in content:

            if isinstance(block, str):

                text_blocks.append(block)

            elif isinstance(block, dict):

                if block.get("type") not in {
                    None,
                    "text",
                    "output_text"
                }:
                    continue

                text = block.get("text")

                if isinstance(text, str):
                    text_blocks.append(text)

        return "\n".join(text_blocks).strip()

    return ""


# ==========================================
# 3. END-TO-END RAG GENERATION
# ==========================================

def generate_answer(
    question: str,
    retriever,
    llm: BaseChatModel
) -> dict:

    question = question.strip()

    if not question:
        raise ValueError(
            "Question cannot be empty"
        )

    total_start = time.perf_counter()


    # --------------------------------------
    # STEP 1: RETRIEVE DOCUMENTS
    # --------------------------------------

    retrieval_start = time.perf_counter()

    documents = retriever.invoke(question)

    retrieval_ms = (
        time.perf_counter() - retrieval_start
    ) * 1000

    logger.info(
        "Retrieved %d documents",
        len(documents)
    )


    # --------------------------------------
    # STEP 2: BUILD EVIDENCE CONTEXT
    # --------------------------------------

    context_start = time.perf_counter()

    evidence = build_context(documents)

    context_ms = (
        time.perf_counter() - context_start
    ) * 1000

    logger.info(
        "Evidence status: %s",
        evidence["status"]
    )


    # --------------------------------------
    # STEP 3: EVIDENCE GUARD
    # --------------------------------------

    # Do not invoke the LLM when no relevant
    # evidence is available.

    if evidence["status"] != "evidence_available":

        logger.info(
            "LLM generation skipped: %s",
            evidence["status"]
        )

        return {
            "question": question,
            "status": evidence["status"],

            "answer": (
                "The available automotive knowledge "
                "base does not contain sufficient "
                "relevant evidence to answer "
                "this question."
            ),

            "llm_called": False,

            "provider": None,
            "model": None,
            "prompt_version": PROMPT_VERSION,
            "finish_reason": None,

            "retrieved_documents": len(documents),

            "citations": [],

            "generation_context": "",

            "context_statistics": (
                evidence["statistics"]
            ),

            "token_usage": None,
            "provider_statistics": {},

            "retrieval_ms": retrieval_ms,
            "context_ms": context_ms,
            "prompt_ms": 0,
            "generation_ms": 0,

            "total_ms": (
                time.perf_counter() - total_start
            ) * 1000
        }


    # --------------------------------------
    # STEP 4: CONSTRUCT PROMPT
    # --------------------------------------

    prompt_start = time.perf_counter()

    prompt_value = build_prompt(
        question=question,
        context=evidence["context"]
    )

    prompt_ms = (
        time.perf_counter() - prompt_start
    ) * 1000

    logger.info(
        "Prompt constructed successfully"
    )


    # --------------------------------------
    # STEP 5: INVOKE CONFIGURED LLM
    # --------------------------------------

    generation_start = time.perf_counter()

    response = llm.invoke(prompt_value)

    generation_ms = (
        time.perf_counter() - generation_start
    ) * 1000


    # --------------------------------------
    # STEP 6: NORMALIZE RESPONSE
    # --------------------------------------

    answer = extract_answer(response)

    llm_metadata = get_llm_metadata(
        llm,
        response
    )


    # --------------------------------------
    # STEP 7: DETERMINE GENERATION STATUS
    # --------------------------------------

    status = "generated_unvalidated"

    finish_reason = (
        llm_metadata.get("finish_reason")
    )

    if finish_reason in {
        "length",
        "max_tokens"
    }:

        status = "generation_truncated"

    elif finish_reason in {
        "content_filter",
        "safety",
        "blocked"
    }:

        status = "generation_blocked"

    if not answer and status == "generated_unvalidated":

        status = "empty_generation"


    # --------------------------------------
    # STEP 8: BUILD FINAL RESULT
    # --------------------------------------

    result = {
        "question": question,

        "status": status,

        "answer": answer,

        "llm_called": True,

        "prompt_version": PROMPT_VERSION,

        # Common provider metadata
        **llm_metadata,

        "retrieved_documents": len(documents),

        # Evidence registry
        "citations": evidence["citations"],

        # Exact evidence passed to the LLM.
        # Required for faithfulness evaluation.
        "generation_context": evidence["context"],

        "context_statistics": (
            evidence["statistics"]
        ),

        "retrieval_ms": retrieval_ms,

        "context_ms": context_ms,

        "prompt_ms": prompt_ms,

        "generation_ms": generation_ms,

        "total_ms": (
            time.perf_counter() - total_start
        ) * 1000
    }

    return result


# ==========================================
# 4. DISPLAY GENERATED ANSWER
# ==========================================

def display_answer(result: dict):

    print("\nAUTOMOTIVE RAG RESPONSE")
    print("=" * 70)

    print("Question:", result["question"])

    print("Status:", result["status"])

    print("LLM called:", result["llm_called"])

    print("Provider:", result.get("provider"))

    print("Model:", result.get("model"))

    print(
        "Prompt version:",
        result.get("prompt_version")
    )

    print(
        "Retrieved documents:",
        result.get("retrieved_documents")
    )


    # --------------------------------------
    # GENERATED ANSWER
    # --------------------------------------

    print("\nGENERATED ANSWER")
    print("-" * 70)

    print(result["answer"])


    # --------------------------------------
    # AVAILABLE EVIDENCE
    # --------------------------------------

    print("\nAVAILABLE EVIDENCE")
    print("-" * 70)

    citations = result.get("citations", [])

    if not citations:

        print("No accepted evidence.")

    for citation in citations:

        print(
            f"[{citation['evidence_id']}] "
            f"{citation.get('ais_code')}"
        )

        print(
            "Title:",
            citation.get("title")
        )

        print(
            "PDF page:",
            citation.get("page_number")
        )

        print(
            "Table:",
            citation.get("table_number")
        )

        print(
            "Source:",
            citation.get("source_url")
        )

        print(
            "Chunk ID:",
            citation.get("chunk_id")
        )

        score = citation.get("reranker_score")

        if isinstance(score, (int, float)):

            print(
                f"Reranker score: {score:.4f}"
            )

        print()


    # --------------------------------------
    # EXECUTION STATISTICS
    # --------------------------------------

    print("\nEXECUTION STATISTICS")
    print("-" * 70)

    print(
        f"Retrieval: "
        f"{result['retrieval_ms']:.2f} ms"
    )

    print(
        f"Context building: "
        f"{result['context_ms']:.2f} ms"
    )

    print(
        f"Prompt construction: "
        f"{result['prompt_ms']:.2f} ms"
    )

    print(
        f"Generation: "
        f"{result['generation_ms']:.2f} ms"
    )

    print(
        f"Total: "
        f"{result['total_ms']:.2f} ms"
    )

    print(
        f"Total seconds: "
        f"{result['total_ms'] / 1000:.3f} s"
    )

    print(
        "Finish reason:",
        result.get("finish_reason")
    )


    # --------------------------------------
    # TOKEN USAGE
    # --------------------------------------

    print("\nTOKEN USAGE")
    print("-" * 70)

    usage = result.get("token_usage")

    if usage:

        print(
            "Input tokens:",
            usage.get("input_tokens")
        )

        print(
            "Output tokens:",
            usage.get("output_tokens")
        )

        print(
            "Total tokens:",
            usage.get("total_tokens")
        )

    else:

        print("Token usage unavailable.")


    # --------------------------------------
    # PROVIDER STATISTICS
    # --------------------------------------

    print("\nPROVIDER STATISTICS")
    print("-" * 70)

    provider_stats = result.get(
        "provider_statistics", {}
    )

    if provider_stats:

        print(
            json.dumps(
                provider_stats,
                indent=4,
                default=str
            )
        )

        tokens_per_second = provider_stats.get(
            "tokens_per_second"
        )

        if tokens_per_second is not None:

            print(
                f"\nGeneration speed: "
                f"{tokens_per_second:.2f} tokens/sec"
            )

        # Convert Ollama nanosecond durations
        # into seconds for readability.

        duration_fields = {
            "load_duration_ns": "Model loading",
            "prompt_eval_duration_ns": "Prompt processing",
            "eval_duration_ns": "Token generation",
            "total_duration_ns": "Total model duration"
        }

        for field, label in duration_fields.items():

            duration = provider_stats.get(field)

            if isinstance(duration, (int, float)):

                print(
                    f"{label}: "
                    f"{duration / 1e9:.3f} seconds"
                )

    else:

        print(
            "No provider-specific statistics."
        )


    # --------------------------------------
    # CONTEXT STATISTICS
    # --------------------------------------

    print("\nCONTEXT STATISTICS")
    print("-" * 70)

    print(
        json.dumps(
            result.get("context_statistics", {}),
            indent=4
        )
    )


# ==========================================
# 5. SAVE EVALUATION RESULTS
# ==========================================

def save_result(result: dict):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    record = {
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),

        **result
    }

    with OUTPUT_FILE.open(
        "a",
        encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                record,
                ensure_ascii=False,
                default=str
            ) + "\n"
        )

    logger.info(
        "Evaluation result saved to %s",
        OUTPUT_FILE
    )


# ==========================================
# 6. MAIN INTERACTIVE TEST
# ==========================================

def main():

    logging.basicConfig(
        level=logging.INFO,

        format=(
            "%(asctime)s | "
            "%(levelname)s | "
            "%(message)s"
        )
    )

    print("\nAUTOMOTIVE RAG GENERATION TEST")
    print("=" * 70)

    # Initialize LLM once.
    # Configuration is loaded before retrieval.

    print("\nInitializing configured LLM...")

    llm = create_llm()

    # Initialize retrieval engine once.

    print("\nInitializing retrieval engine...")

    retriever = create_retriever()

    print("\nSystem initialized successfully.")

    print("Type 'exit' or 'quit' to stop.")


    # --------------------------------------
    # INTERACTIVE QUERY LOOP
    # --------------------------------------

    while True:

        try:

            question = input(
                "\nEnter automotive query: "
            ).strip()

        except (KeyboardInterrupt, EOFError):

            print("\nExiting generation test.")
            break

        if question.lower() in {
            "exit",
            "quit"
        }:

            print("Exiting generation test.")
            break

        if not question:

            continue

        try:

            result = generate_answer(
                question=question,
                retriever=retriever,
                llm=llm
            )

            display_answer(result)

            save_result(result)

        except Exception as error:

            logger.error(
                "Generation failed: %s",
                type(error).__name__
            )

            error_result = {
                "question": question,
                "status": "execution_error",
                "error_type": type(error).__name__,
                "prompt_version": PROMPT_VERSION
            }

            try:
                save_result(error_result)
            except Exception:
                logger.error(
                    "Unable to save error record."
                )

            print(
                "\nQuery execution failed. "
                "Please check the configuration "
                "and try again."
            )


if __name__ == "__main__":
    main()
