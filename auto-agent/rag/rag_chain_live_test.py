
"""
Live end-to-end testing of the LCEL RAG chain.

Uses:
    - ChromaDB
    - BM25
    - Cross-encoder reranking
    - Ollama or configured LLM provider
    - Structured generation
    - Deterministic response validation
    - LCEL composition
"""

import json
import time
import logging

from pathlib import Path

from datetime import (
    datetime,
    timezone
)

from pydantic import ValidationError

from rag_chain import (
    create_rag_chain,
    CHAIN_VERSION
)


# ==========================================
# 1. CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(
    __file__
).resolve().parents[1]


OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "rag_chain_results.jsonl"
)


TOP_K = 5

CANDIDATE_K = 30

# True:
#     Local developer evaluation.
#     Includes internal results.
#
# False:
#     Public response only.

DEVELOPER_MODE = True


# ==========================================
# 2. SAVE RESULTS
# ==========================================

def save_result(record):

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output = {
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),

        "chain_version": CHAIN_VERSION,

        **record
    }

    with OUTPUT_FILE.open(
        "a",
        encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                output,
                ensure_ascii=False,
                default=str
            ) + "\n"
        )


# ==========================================
# 3. DISPLAY PUBLIC RESPONSE
# ==========================================

def display_public_response(response):

    print("\n" + "=" * 70)

    print("PUBLIC RESPONSE")

    print("=" * 70)

    print(
        json.dumps(
            response,
            indent=4,
            ensure_ascii=False,
            default=str
        )
    )


# ==========================================
# 4. DISPLAY INTERNAL DIAGNOSTICS
# ==========================================

def display_diagnostics(result):

    print("\n" + "=" * 70)

    print("DEVELOPER DIAGNOSTICS")

    print("=" * 70)

    fields = [
        "status",
        "generation_status",
        "answer_status",
        "llm_called",
        "schema_validation_passed",
        "evidence_validation_status",
        "automatic_release_allowed",
        "requires_human_review",
        "release_status",
        "provider",
        "model",
        "finish_reason",
        "retrieval_ms",
        "context_ms",
        "generation_ms",
        "validation_ms",
        "pipeline_total_ms"
    ]

    for field in fields:

        print(
            f"{field}: {result.get(field)}"
        )

    report = result.get(
        "validation_report"
    )

    if isinstance(report, dict):

        print("\nVALIDATION REPORT")

        print(
            json.dumps(
                report,
                indent=4,
                ensure_ascii=False
            )
        )


# ==========================================
# 5. MAIN EXECUTION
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

    print(
        "Initializing automotive RAG chain..."
    )

    chain = create_rag_chain(
        top_k=TOP_K,
        candidate_k=CANDIDATE_K
    )

    print("\nRAG chain ready.")

    print(
        "Developer mode:",
        DEVELOPER_MODE
    )

    print(
        "Type 'exit' or 'quit' to stop."
    )


    while True:

        question = input(
            "\nEngineering question: "
        ).strip()

        if question.lower() in {
            "exit",
            "quit"
        }:

            break

        if not question:

            continue


        start = time.perf_counter()

        try:

            config = {
                "tags": [
                    "live-test",
                    "capstone"
                ],

                "metadata": {
                    "chain_version": CHAIN_VERSION,
                    "top_k": TOP_K,
                    "candidate_k": CANDIDATE_K
                }
            }


            if DEVELOPER_MODE:

                # Execute generation only once.

                result = chain.invoke_internal(
                    question,
                    config=config
                )

                # Apply the same public projection
                # used by the public LCEL chain.

                public = (
                    chain.public_projection.invoke(
                        result
                    )
                )

                display_public_response(
                    public
                )

                display_diagnostics(
                    result
                )

                record = {
                    "question": question,

                    "execution_mode": "developer",

                    "internal_result": result,

                    "public_response": public
                }


            else:

                public = chain.invoke(
                    question,
                    config=config
                )

                display_public_response(
                    public
                )

                record = {
                    "question": question,

                    "execution_mode": "public",

                    "public_response": public
                }


            elapsed_ms = (
                time.perf_counter() - start
            ) * 1000

            record["chain_execution_ms"] = (
                elapsed_ms
            )

            save_result(record)

            print(
                "\nChain execution:",
                f"{elapsed_ms:.2f} ms"
            )

            print(
                "Result saved:",
                OUTPUT_FILE
            )


        except ValidationError:

            print(
                "Invalid question. Check the "
                "input length and format."
            )


        except Exception as error:

            logging.error(
                "Live test failed: %s",
                type(error).__name__
            )


if __name__ == "__main__":

    main()
