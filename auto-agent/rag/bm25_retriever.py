
"""
BM25 keyword retrieval for automotive standards.

Features:
- Automotive-specific tokenization
- Metadata-aware corpus construction
- Optional AIS source filtering
- Ranked keyword retrieval
- Shared chunk IDs with ChromaDB
"""

from performance_timing import timed, timed_call

import json
import time
import logging

from pathlib import Path
from collections import defaultdict

import numpy as np

from rank_bm25 import BM25Okapi

from automotive_tokenizer import automotive_tokenize
from metadata_utils import normalize_ais_code
from query_analyzer import analyze_query


# ==========================================================
# CONFIGURATION
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "arai_chunks_embedding_ready.jsonl"
)

TOP_K = 5

K1 = 1.5

B = 0.75

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# ==========================================================
# BM25 RETRIEVER
# ==========================================================

class AutomotiveBM25Retriever:

    @timed('bm25.initialize')
    def __init__(self):

        start_time = time.perf_counter()

        self.records = []

        self.tokenized_corpus = []

        self.standard_indices = defaultdict(list)

        self.id_to_index = {}

        logger.info("Building BM25 index")

        with INPUT_FILE.open(
            "r", encoding="utf-8"
        ) as file:

            for line in file:

                if not line.strip():
                    continue

                record = json.loads(line)

                metadata = record["metadata"]

                # Reuse normalization without changing
                # the original embedding-ready dataset
                base_code = normalize_ais_code(
                    metadata.get("ais_code", "")
                )

                if base_code:

                    metadata["ais_base_code"] = base_code

                # Include metadata in lexical search
                searchable_text = "\n".join([

                    str(metadata.get("ais_code") or ""),

                    str(metadata.get("title") or ""),

                    record["page_content"]
                ])

                tokens = automotive_tokenize(
                    searchable_text
                )

                index = len(self.records)

                chunk_id = record["chunk_id"]

                if chunk_id in self.id_to_index:

                    raise ValueError(
                        f"Duplicate chunk ID: {chunk_id}"
                    )

                self.records.append(record)

                self.tokenized_corpus.append(tokens)

                self.id_to_index[chunk_id] = index

                if base_code:

                    self.standard_indices[
                        base_code
                    ].append(index)

        if not self.records:

            raise ValueError("BM25 corpus is empty")

        self.bm25 = BM25Okapi(
            self.tokenized_corpus,
            k1=K1,
            b=B
        )

        elapsed = time.perf_counter() - start_time

        logger.info(
            "BM25 index constructed: %s chunks",
            len(self.records)
        )

        logger.info(
            "Unique AIS codes: %s",
            len(self.standard_indices)
        )

        logger.info(
            "Vocabulary size: %s",
            len(self.bm25.idf)
        )

        logger.info(
            "Average document length: %.2f tokens",
            self.bm25.avgdl
        )

        logger.info(
            "Index construction time: %.2f seconds",
            elapsed
        )


    # ======================================================
    # METADATA FILTERING
    # ======================================================

    def get_candidate_indices(
        self,
        ais_codes
    ):

        if not ais_codes:

            return np.arange(
                len(self.records),
                dtype=np.int64
            )

        indices = set()

        for code in ais_codes:

            indices.update(
                self.standard_indices.get(
                    code, []
                )
            )

        return np.array(
            sorted(indices),
            dtype=np.int64
        )


    # ======================================================
    # BM25 SEARCH
    # ======================================================

    @timed('bm25.retrieve')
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

        start_time = time.perf_counter()

        analysis = analyze_query(query)

        ais_codes = (

            analysis["ais_codes"]

            if use_metadata

            else []
        )

        query_tokens = automotive_tokenize(query)

        # Avoid repeatedly scoring identical query terms
        query_tokens = list(
            dict.fromkeys(query_tokens)
        )

        candidate_indices = (
            self.get_candidate_indices(ais_codes)
        )

        results = []

        if (
            query_tokens
            and len(candidate_indices) > 0
        ):

            # Score only eligible candidates.
            # IDF statistics remain corpus-wide.
            scores = np.asarray(

                self.bm25.get_batch_scores(
                    query_tokens,
                    candidate_indices.tolist()
                ),

                dtype=float
            )

            # Keep candidates with actual lexical overlap
            query_token_set = set(query_tokens)

            matched_positions = [

                position

                for position, index in enumerate(
                    candidate_indices
                )

                if query_token_set.intersection(
                    self.bm25.doc_freqs[int(index)]
                )
            ]

            ranked_positions = sorted(

                matched_positions,

                key=lambda position: (
                    -scores[position],
                    int(candidate_indices[position])
                )

            )[:top_k]

            for position in ranked_positions:

                index = int(
                    candidate_indices[position]
                )

                record = self.records[index]

                results.append({

                    "chunk_id":
                        record["chunk_id"],

                    "page_content":
                        record["page_content"],

                    "metadata":
                        record["metadata"],

                    "bm25_score":
                        float(scores[position])
                })

        elapsed_ms = (
            time.perf_counter() - start_time
        ) * 1000

        return {

            "query": query,

            "query_tokens": query_tokens,

            "query_type": analysis["query_type"],

            "detected_ais_codes":
                analysis["ais_codes"],

            "metadata_filter": (

                analysis["metadata_filter"]

                if use_metadata

                else None
            ),

            "retrieval_method": (

                "metadata_constrained_bm25"

                if ais_codes

                else "bm25_keyword_search"
            ),

            "candidate_count":
                len(candidate_indices),

            "top_k": top_k,

            "result_count": len(results),

            "latency_ms": round(elapsed_ms, 2),

            "status": (

                "success"

                if results

                else "no_results"
            ),

            "results": results
        }


# ==========================================================
# DISPLAY RESULTS
# ==========================================================

def display_results(response):

    print("\n" + "=" * 80)

    print("QUERY:", response["query"])

    print("TOKENS:", response["query_tokens"])

    print("METHOD:", response["retrieval_method"])

    print(
        "METADATA FILTER:",
        response["metadata_filter"]
    )

    print(
        "CANDIDATE COUNT:",
        response["candidate_count"]
    )

    print("LATENCY:", response["latency_ms"], "ms")

    print("RESULT COUNT:", response["result_count"])

    print("STATUS:", response["status"])

    for rank, result in enumerate(
        response["results"], start=1
    ):

        metadata = result["metadata"]

        print("\n" + "-" * 80)

        print("RANK:", rank)

        print(
            "BM25 SCORE:",
            round(result["bm25_score"], 4)
        )

        print("AIS CODE:", metadata.get("ais_code"))

        print("TITLE:", metadata.get("title"))

        print(
            "PAGE:",
            metadata.get(
                "page_number",
                "Not available"
            )
        )

        print(
            "SOURCE:",
            metadata.get("source_url")
        )

        print("CHUNK ID:", result["chunk_id"])

        print("\nRETRIEVED CONTENT:\n")

        print(result["page_content"])


# ==========================================================
# INTERACTIVE TEST
# ==========================================================

def main():

    retriever = AutomotiveBM25Retriever()

    print("\nAUTOMOTIVE BM25 RETRIEVAL")

    print("=" * 60)

    print("Indexed chunks:", len(retriever.records))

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
                top_k=TOP_K,
                use_metadata=True
            )

            display_results(response)

        except Exception as error:

            logger.exception(
                "BM25 retrieval failed: %s",
                error
            )


if __name__ == "__main__":

    main()
