
"""
Hybrid automotive knowledge retrieval using
Semantic Search + BM25 + Reciprocal Rank Fusion.
"""

from performance_timing import timed, timed_call

import json
import time
import logging

from pathlib import Path

from retriever import AutomotiveRetriever
from bm25_retriever import AutomotiveBM25Retriever
from query_analyzer import analyze_query


PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "hybrid_search_results.jsonl"
)

TOP_K = 5
CANDIDATE_K = 30
RRF_K = 60

logger = logging.getLogger(__name__)


class AutomotiveHybridRetriever:

    @timed('hybrid.initialize')
    def __init__(self):

        logger.info("Initializing semantic retriever")

        self.semantic_retriever = AutomotiveRetriever()

        logger.info("Initializing BM25 retriever")

        self.bm25_retriever = AutomotiveBM25Retriever()

        vector_count = (
            self.semantic_retriever
            .vector_store.collection.count()
        )

        bm25_count = len(
            self.bm25_retriever.records
        )

        if vector_count != bm25_count:

            raise ValueError(
                "Semantic and BM25 corpus count mismatch"
            )

        logger.info(
            "Hybrid retriever initialized: %s chunks",
            vector_count
        )


    @timed('rrf')
    def reciprocal_rank_fusion(
        self,
        semantic_results,
        bm25_results,
        rrf_k=RRF_K
    ):

        if rrf_k <= 0:
            raise ValueError("rrf_k must be positive")

        fused = {}

        branches = [

            ("semantic", semantic_results),

            ("bm25", bm25_results)
        ]

        for method, results in branches:

            seen_ids = set()

            for rank, result in enumerate(
                results, start=1
            ):

                chunk_id = result["chunk_id"]

                if chunk_id in seen_ids:
                    continue

                seen_ids.add(chunk_id)

                if chunk_id not in fused:

                    fused[chunk_id] = {

                        "chunk_id": chunk_id,

                        "page_content":
                            result["page_content"],

                        "metadata":
                            result["metadata"],

                        "semantic_rank": None,

                        "bm25_rank": None,

                        "similarity_score": None,

                        "bm25_score": None,

                        "rrf_score": 0.0
                    }

                entry = fused[chunk_id]

                entry["rrf_score"] += (
                    1 / (rrf_k + rank)
                )

                if method == "semantic":

                    entry["semantic_rank"] = rank

                    entry["similarity_score"] = (
                        result["similarity_score"]
                    )

                else:

                    entry["bm25_rank"] = rank

                    entry["bm25_score"] = (
                        result["bm25_score"]
                    )

        ranked_results = sorted(

            fused.values(),

            key=lambda item: (

                -item["rrf_score"],

                min(
                    item["semantic_rank"] or float("inf"),
                    item["bm25_rank"] or float("inf")
                ),

                item["chunk_id"]
            )
        )

        for rank, result in enumerate(
            ranked_results, start=1
        ):

            result["hybrid_rank"] = rank

            result["retrieval_sources"] = [

                method

                for method in ["semantic", "bm25"]

                if result[f"{method}_rank"] is not None
            ]

        return ranked_results


    def retrieve(
        self,
        query: str,
        top_k: int = TOP_K,
        candidate_k: int = CANDIDATE_K,
        use_metadata: bool = True
    ):

        query = query.strip()

        if not query:
            raise ValueError("Query cannot be empty")

        if top_k < 1:
            raise ValueError("top_k must be positive")

        if candidate_k < top_k:

            raise ValueError(
                "candidate_k must be >= top_k"
            )

        start_time = time.perf_counter()

        analysis = analyze_query(query)

        # -----------------------------------------
        # Branch 1: Semantic retrieval
        # -----------------------------------------

        semantic_response = (
            self.semantic_retriever.retrieve(

                query=query,

                top_k=candidate_k,

                use_metadata=use_metadata
            )
        )

        # -----------------------------------------
        # Branch 2: BM25 retrieval
        # -----------------------------------------

        bm25_response = (
            self.bm25_retriever.retrieve(

                query=query,

                top_k=candidate_k,

                use_metadata=use_metadata
            )
        )

        semantic_results = semantic_response["results"]

        bm25_results = bm25_response["results"]

        semantic_ids = {

            item["chunk_id"]

            for item in semantic_results
        }

        bm25_ids = {

            item["chunk_id"]

            for item in bm25_results
        }

        # -----------------------------------------
        # Reciprocal Rank Fusion
        # -----------------------------------------

        fusion_start = time.perf_counter()

        fused_results = self.reciprocal_rank_fusion(

            semantic_results,

            bm25_results
        )

        fusion_latency_ms = (

            time.perf_counter() - fusion_start

        ) * 1000

        final_results = fused_results[:top_k]

        total_latency_ms = (

            time.perf_counter() - start_time

        ) * 1000

        return {

            "query": query,

            "query_type":
                analysis["query_type"],

            "detected_ais_codes":
                analysis["ais_codes"],

            "metadata_filter": (

                analysis["metadata_filter"]

                if use_metadata

                else None
            ),

            "retrieval_method": "hybrid_rrf",

            "rrf_k": RRF_K,

            "candidate_k": candidate_k,

            "top_k": top_k,

            "semantic_candidate_count":
                len(semantic_results),

            "bm25_candidate_count":
                len(bm25_results),

            "overlapping_candidates":
                len(semantic_ids & bm25_ids),

            "unique_candidates":
                len(fused_results),

            "semantic_latency_ms":
                semantic_response["latency_ms"],

            "bm25_latency_ms":
                bm25_response["latency_ms"],

            "fusion_latency_ms":
                round(fusion_latency_ms, 2),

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
        "Overlapping candidates:",
        response["overlapping_candidates"]
    )

    print(
        "Unique candidates:",
        response["unique_candidates"]
    )

    print("\nLATENCY BREAKDOWN")

    print(
        "Semantic:",
        response["semantic_latency_ms"], "ms"
    )

    print(
        "BM25:",
        response["bm25_latency_ms"], "ms"
    )

    print(
        "RRF fusion:",
        response["fusion_latency_ms"], "ms"
    )

    print(
        "Total:",
        response["latency_ms"], "ms"
    )

    print("STATUS:", response["status"])

    for result in response["results"]:

        metadata = result["metadata"]

        print("\n" + "-" * 80)

        print("HYBRID RANK:", result["hybrid_rank"])

        print(
            "RRF SCORE:",
            round(result["rrf_score"], 6)
        )

        print("SEMANTIC RANK:", result["semantic_rank"])

        print("BM25 RANK:", result["bm25_rank"])

        print("SIMILARITY:", result["similarity_score"])

        print("BM25 SCORE:", result["bm25_score"])

        print("AIS CODE:", metadata.get("ais_code"))

        print("TITLE:", metadata.get("title"))

        print(
            "PAGE:",
            metadata.get("page_number", "Not available")
        )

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
        "a", encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                response,
                ensure_ascii=False
            ) + "\n"
        )


def main():

    logging.basicConfig(level=logging.INFO)

    retriever = AutomotiveHybridRetriever()

    print("\nAUTOMOTIVE HYBRID RETRIEVAL")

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
                "Hybrid retrieval failed: %s",
                error
            )


if __name__ == "__main__":

    main()
