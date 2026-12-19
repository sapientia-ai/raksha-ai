
"""
Advanced automotive knowledge retrieval.

Semantic + BM25 + RRF
+ Cross-encoder reranking
+ Exact clause prioritization.
"""

from performance_timing import timed, timed_call

import json
import time
import logging

from pathlib import Path

from hybrid_retriever import AutomotiveHybridRetriever

from reranker import AutomotiveReranker

from clause_utils import (
    extract_clause_ids,
    prioritize_clauses
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_FILE = (

    PROJECT_ROOT

    / "data"

    / "evaluation"

    / "advanced_retrieval_results.jsonl"
)

TOP_K = 5

CANDIDATE_K = 30

logger = logging.getLogger(__name__)


class AutomotiveAdvancedRetriever:

    @timed('advanced.initialize')
    def __init__(self):

        self.hybrid = AutomotiveHybridRetriever()

        self.reranker = AutomotiveReranker()


    @timed('advanced.retrieve')
    def retrieve(
        self,
        query: str,
        top_k: int = TOP_K,
        candidate_k: int = CANDIDATE_K,
        use_metadata: bool = True,
        use_clause_priority: bool = True
    ):

        if not query.strip():
            raise ValueError("Query cannot be empty")

        if top_k < 1:
            raise ValueError("top_k must be positive")

        if candidate_k < top_k:

            raise ValueError(
                "candidate_k must be >= top_k"
            )

        start_time = time.perf_counter()

        # -----------------------------------------
        # Retrieve both candidate lists
        # -----------------------------------------

        semantic = self.hybrid.semantic_retriever.retrieve(

            query=query,

            top_k=candidate_k,

            use_metadata=use_metadata
        )

        bm25 = self.hybrid.bm25_retriever.retrieve(

            query=query,

            top_k=candidate_k,

            use_metadata=use_metadata
        )

        # -----------------------------------------
        # Fuse all candidates using RRF
        # -----------------------------------------

        fusion_start = time.perf_counter()

        fused = self.hybrid.reciprocal_rank_fusion(

            semantic["results"],

            bm25["results"]
        )

        fusion_latency_ms = (

            time.perf_counter() - fusion_start

        ) * 1000

        # -----------------------------------------
        # Rerank ALL unique candidates
        # -----------------------------------------

        reranked = self.reranker.rerank(

            query=query,

            candidates=fused,

            top_k=max(1, len(fused))
        )

        # -----------------------------------------
        # Exact clause prioritization
        # -----------------------------------------

        if use_clause_priority:

            final_ranked = prioritize_clauses(

                query,

                reranked["results"]
            )

        else:

            final_ranked = reranked["results"]

            for rank, item in enumerate(
                final_ranked, start=1
            ):

                item["final_rank"] = rank

        final_results = final_ranked[:top_k]

        total_latency_ms = (

            time.perf_counter() - start_time

        ) * 1000

        return {

            "query": query,

            "retrieval_method":
                "hybrid_cross_encoder",

            "detected_ais_codes":
                semantic["detected_ais_codes"],

            "metadata_filter":
                semantic["metadata_filter"],

            "detected_clauses":
                extract_clause_ids(query),

            "clause_priority_enabled":
                use_clause_priority,

            "top_k": top_k,

            "candidate_k": candidate_k,

            "semantic_candidate_count":
                len(semantic["results"]),

            "bm25_candidate_count":
                len(bm25["results"]),

            "unique_candidates":
                len(fused),

            "reranked_candidates":
                reranked["candidate_count"],

            "semantic_latency_ms":
                semantic["latency_ms"],

            "bm25_latency_ms":
                bm25["latency_ms"],

            "fusion_latency_ms":
                round(fusion_latency_ms, 2),

            "reranker_latency_ms":
                reranked["latency_ms"],

            "latency_ms":
                round(total_latency_ms, 2),

            "result_count":
                len(final_results),

            "status": (

                "success"

                if final_results

                else "no_results"
            ),

            "results": final_results
        }


def display_results(response):

    print("\n" + "=" * 80)

    print("QUERY:", response["query"])

    print("METHOD:", response["retrieval_method"])

    print("METADATA FILTER:", response["metadata_filter"])

    print("DETECTED CLAUSES:", response["detected_clauses"])

    print("STATUS:", response["status"])

    print("\nCANDIDATE ANALYSIS")

    print(

        "Semantic candidates:",

        response["semantic_candidate_count"]
    )

    print(

        "BM25 candidates:",

        response["bm25_candidate_count"]
    )

    print(

        "Unique candidates:",

        response["unique_candidates"]
    )

    print(

        "Reranked candidates:",

        response["reranked_candidates"]
    )

    print("\nLATENCY BREAKDOWN")

    for key in [

        "semantic_latency_ms",

        "bm25_latency_ms",

        "fusion_latency_ms",

        "reranker_latency_ms",

        "latency_ms"
    ]:

        print(f"{key}: {response[key]} ms")

    for result in response["results"]:

        metadata = result["metadata"]

        print("\n" + "-" * 80)

        print("FINAL RANK:", result["final_rank"])

        print("RRF RANK:", result["hybrid_rank"])

        print("RERANKER RANK:", result["reranker_rank"])

        print("SEMANTIC RANK:", result["semantic_rank"])

        print("BM25 RANK:", result["bm25_rank"])

        print(

            "RERANKER SCORE:",

            round(result["reranker_score"], 4)
        )

        print(

            "EXACT CLAUSE MATCH:",

            result.get("exact_clause_match")
        )

        print(

            "MATCHED CLAUSES:",

            result.get("matched_clauses", [])
        )

        print("AIS CODE:", metadata.get("ais_code"))

        print("TITLE:", metadata.get("title"))

        print("PAGE:", metadata.get("page_number"))

        print("SOURCE:", metadata.get("source_url"))

        print("CHUNK ID:", result["chunk_id"])

        print("\nRETRIEVED CONTENT:\n")

        print(result["page_content"])


def save_results(response):

    OUTPUT_FILE.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    with OUTPUT_FILE.open(

        "a",

        encoding="utf-8"

    ) as file:

        file.write(

            json.dumps(

                response,

                ensure_ascii=False

            ) + "\n"
        )


def main():

    logging.basicConfig(level=logging.INFO)

    retriever = AutomotiveAdvancedRetriever()

    print("\nAUTOMOTIVE ADVANCED RETRIEVAL")

    print("=" * 60)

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

            response = retriever.retrieve(query)

            display_results(response)

            save_results(response)

        except Exception as error:

            logger.exception(

                "Advanced retrieval failed: %s",

                error
            )


if __name__ == "__main__":

    main()
