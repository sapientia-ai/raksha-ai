
"""
Interactive structured RAG evaluation.

Preserves the unstructured generation baseline
and saves structured results separately.
"""

import json
import logging

from pathlib import Path
from datetime import datetime, timezone

from llm_config import create_llm

from langchain_retriever import create_retriever

from structured_generation import (
    AutomotiveStructuredGenerator
)


logger = logging.getLogger(__name__)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = (
    PROJECT_ROOT / "data" / "evaluation"
)

OUTPUT_FILE = (
    OUTPUT_DIR / "structured_generation_results.jsonl"
)


# ==========================================
# 1. DISPLAY STRUCTURED RESPONSE
# ==========================================

def display_result(result: dict):

    print("\nSTRUCTURED AUTOMOTIVE RAG RESPONSE")
    print("=" * 70)

    print("Question:", result["question"])

    print("Execution status:", result["status"])

    print(
        "Answer status:",
        result.get("answer_status")
    )

    print(
        "LLM called:",
        result.get("llm_called")
    )

    print(
        "Schema validation:",
        result.get("schema_validation_passed")
    )

    print(
        "Evidence validation:",
        result.get("evidence_validation_status")
    )

    print(
        "Provider:",
        result.get("provider")
    )

    print(
        "Model:",
        result.get("model")
    )


    # --------------------------------------
    # STRUCTURED ANSWER
    # --------------------------------------

    print("\nSTRUCTURED ANSWER")
    print("-" * 70)

    structured_response = result.get(
        "structured_response"
    )

    if structured_response is not None:

        print(
            json.dumps(
                structured_response,
                indent=4,
                ensure_ascii=False
            )
        )

        print("\nRESPONSE STATISTICS")
        print("-" * 70)

        print(
            "Standards:",
            len(
                structured_response[
                    "applicable_standards"
                ]
            )
        )

        print(
            "Technical claims:",
            len(
                structured_response[
                    "technical_claims"
                ]
            )
        )

        print(
            "Limitations:",
            len(
                structured_response[
                    "limitations"
                ]
            )
        )

        print(
            "Clarification questions:",
            len(
                structured_response[
                    "clarification_questions"
                ]
            )
        )

        verification_count = sum(
            claim["requires_source_verification"]
            for claim in structured_response[
                "technical_claims"
            ]
        )

        print(
            "Claims requiring source verification:",
            verification_count
        )

    else:

        print("No valid structured response.")


    # --------------------------------------
    # PARSING ERRORS
    # --------------------------------------

    if result.get("parsing_error"):

        print("\nPARSING ERROR")
        print("-" * 70)

        print(result["parsing_error"])


    # --------------------------------------
    # EVIDENCE REGISTRY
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

        print()


    # --------------------------------------
    # PERFORMANCE METRICS
    # --------------------------------------

    print("\nEXECUTION STATISTICS")
    print("-" * 70)

    fields = {
        "retrieval_ms": "Retrieval",
        "context_ms": "Context building",
        "prompt_ms": "Prompt construction",
        "generation_ms": "Structured generation",
        "total_ms": "Total"
    }

    for field, label in fields.items():

        duration = result.get(field)

        if isinstance(duration, (int, float)):

            print(
                f"{label}: {duration:.2f} ms"
            )

    print(
        "Finish reason:",
        result.get("finish_reason")
    )


    print("\nTOKEN USAGE")
    print("-" * 70)

    print(
        json.dumps(
            result.get("token_usage"),
            indent=4
        )
    )


    print("\nPROVIDER STATISTICS")
    print("-" * 70)

    print(
        json.dumps(
            result.get("provider_statistics", {}),
            indent=4,
            default=str
        )
    )


    print("\nCONTEXT STATISTICS")
    print("-" * 70)

    print(
        json.dumps(
            result.get("context_statistics", {}),
            indent=4
        )
    )


# ==========================================
# 2. SAVE EVALUATION RESULT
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
        "Saved structured evaluation to %s",
        OUTPUT_FILE
    )


# ==========================================
# 3. MAIN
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

    print("\nSTRUCTURED AUTOMOTIVE RAG TEST")
    print("=" * 70)

    print("\nInitializing configured LLM...")

    llm = create_llm()

    print("\nInitializing retrieval engine...")

    retriever = create_retriever()

    generator = AutomotiveStructuredGenerator(
        retriever=retriever,
        llm=llm
    )

    print("\nSystem initialized successfully.")

    print("Type 'exit' or 'quit' to stop.")

    while True:

        try:

            question = input(
                "\nEnter automotive query: "
            ).strip()

        except (KeyboardInterrupt, EOFError):

            print("\nExiting test.")
            break

        if question.lower() in {
            "exit",
            "quit"
        }:

            break

        if not question:

            continue

        try:

            result = generator.generate(
                question
            )

            save_result(result)

            display_result(result)

        except Exception as error:

            logger.error(
                "Query execution failed: %s",
                type(error).__name__
            )

            save_result(
                {
                    "question": question,

                    "status": "execution_error",

                    "error_type": (
                        type(error).__name__
                    )
                }
            )


if __name__ == "__main__":
    main()
