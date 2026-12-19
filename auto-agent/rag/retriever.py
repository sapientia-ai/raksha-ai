
"""
Semantic retrieval for the Automotive Engineering
Issue Investigation Agent.

Baseline: vector similarity search using ChromaDB.
"""

from performance_timing import timed, timed_call

import time
import json
import logging

from pathlib import Path

from vector_store import AutomotiveVectorStore
from query_analyzer import analyze_query

# ==========================================================
# CONFIGURATION
# ==========================================================

TOP_K = 5

PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = PROJECT_ROOT / "data" / "evaluation"

OUTPUT_FILE = OUTPUT_DIR / "semantic_search_results.jsonl"

logger = logging.getLogger(__name__)


# ==========================================================
# RETRIEVER
# ==========================================================


class AutomotiveRetriever:

    @timed('semantic.initialize')
    def __init__(self):

        self.vector_store = AutomotiveVectorStore()


    @timed('semantic.retrieve')
    def retrieve(
        self,
        query: str,
        top_k: int = TOP_K,
        use_metadata: bool = True
    ):

        query = query.strip()

        if not query:
            raise ValueError("Query cannot be empty")

        if top_k < 1:
            raise ValueError("top_k must be positive")

        from embeddings import QUERY_PREFIX

        embedding_model = (
            self.vector_store.embedding_model
        )

        token_count = embedding_model.count_tokens(
            QUERY_PREFIX + query
        )

        if token_count > embedding_model.max_tokens:

            raise ValueError(
                "Query exceeds embedding model token limit"
            )

        start_time = time.perf_counter()

        # ------------------------------------------
        # Analyze query
        # ------------------------------------------

        analysis = analyze_query(query)

        metadata_filter = (
            analysis["metadata_filter"]
            if use_metadata
            else None
        )

        # ------------------------------------------
        # Retrieve relevant chunks
        # ------------------------------------------

        results = self.vector_store.search(
            query=query,
            top_k=top_k,
            where=metadata_filter
        )

        elapsed_ms = (
            time.perf_counter() - start_time
        ) * 1000

        retrieval_method = (
            "metadata_constrained_semantic"
            if metadata_filter
            else "semantic_vector_search"
        )

        # ------------------------------------------
        # Build response
        # ------------------------------------------

        return {

            "query": query,

            "query_type":
                analysis["query_type"],

            "detected_ais_codes":
                analysis["ais_codes"],

            "metadata_filter":
                metadata_filter,

            "retrieval_method":
                retrieval_method,

            "top_k": top_k,

            "result_count": len(results),

            "latency_ms": round(elapsed_ms, 2),

            "status":
                "success" if results else "no_results",

            "results": results
        }


# ==========================================================
# DISPLAY RESULTS
# ==========================================================

def display_results(response):

    print("\n" + "=" * 80)

    print("QUERY:", response["query"])

    print("METHOD:", response["retrieval_method"])
    print(
    "QUERY TYPE:",
    response.get("query_type")
)

    print(
    "DETECTED AIS CODES:",
    response.get("detected_ais_codes")
)

    print(
    "METADATA FILTER:",
     response.get("metadata_filter")
)

    print(
    "STATUS:",
    response.get("status")
)

    print("LATENCY:", response["latency_ms"], "ms")

    print("RESULT COUNT:", response["result_count"])

    for rank, result in enumerate(
        response["results"], start=1
    ):

        metadata = result["metadata"]

        print("\n" + "-" * 80)

        print("RANK:", rank)

        print(
            "SIMILARITY:",
            round(result["similarity_score"], 4)
        )

        print(
            "AIS CODE:",
            metadata.get("ais_code", "Unknown")
        )

        print(
            "TITLE:",
            metadata.get("title", "Unknown")
        )

        print(
            "PAGE:",
            metadata.get("page_number", "Not available")
        )

        print(
            "FILE:",
            metadata.get("filename", "Unknown")
        )

        print(
            "SOURCE:",
            metadata.get("source_url", "Not available")
        )

        print(
            "CHUNK ID:",
            result["chunk_id"]
        )

        print("\nRETRIEVED CONTENT:\n")

        print(result["page_content"])


# ==========================================================
# SAVE RESULTS FOR EVALUATION
# ==========================================================

def save_results(response):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "a", encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                response,
                ensure_ascii=False
            ) + "\n"
        )


# ==========================================================
# INTERACTIVE TEST
# ==========================================================

def main():

    retriever = AutomotiveRetriever()

    print("\nAUTOMOTIVE KNOWLEDGE RETRIEVAL")

    print("=" * 60)

    print(
        "Indexed chunks:",
        retriever.vector_store.collection.count()
    )

    print("Type 'exit' to quit.")

    while True:

        query = input(
            "\nEnter automotive query: "
        ).strip()

        if query.lower() in {"exit", "quit"}:

            break

        if not query:

            continue

        try:

            response = retriever.retrieve(
                query,
                top_k=TOP_K
            )

            display_results(response)

            save_results(response)

        except Exception as error:

            logger.exception(
                "Retrieval failed: %s",
                error
            )


if __name__ == "__main__":

    main()
