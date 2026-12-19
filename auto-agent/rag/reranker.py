
"""
Cross-encoder reranking for automotive
engineering evidence retrieval.
"""

from performance_timing import timed, timed_call

import time
import logging

import torch
import numpy as np

from sentence_transformers import CrossEncoder


MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

BATCH_SIZE = 16

MAX_LENGTH = 512

DEVICE = (
    "cuda"
    if torch.cuda.is_available()
    else "cpu"
)

logger = logging.getLogger(__name__)


class AutomotiveReranker:

    @timed('reranker.initialize')
    def __init__(self):

        logger.info(
            "Loading reranker: %s",
            MODEL_NAME
        )

        self.model = CrossEncoder(

            MODEL_NAME,

            device=DEVICE,

            max_length=MAX_LENGTH,

            trust_remote_code=False
        )

        logger.info("Reranker device: %s", DEVICE)


    def build_passage(self, result):

        metadata = result["metadata"]

        return "\n".join([

            f"Standard: {metadata.get('ais_code', '')}",

            f"Title: {metadata.get('title', '')}",

            f"Content: {result['page_content']}"
        ])


    @timed('reranker.predict')
    def rerank(
        self,
        query: str,
        candidates: list,
        top_k: int = 5
    ):

        if not query.strip():
            raise ValueError("Query cannot be empty")

        if top_k < 1:
            raise ValueError("top_k must be positive")

        if not candidates:

            return {
                "results": [],
                "candidate_count": 0,
                "latency_ms": 0.0
            }

        start_time = time.perf_counter()

        pairs = [

            (
                query,
                self.build_passage(result)
            )

            for result in candidates
        ]

        scores = self.model.predict(

            pairs,

            batch_size=BATCH_SIZE,

            show_progress_bar=False,

            convert_to_numpy=True
        )

        scores = np.asarray(scores).reshape(-1)

        if len(scores) != len(candidates):

            raise ValueError(
                "Reranker score count mismatch"
            )

        if not np.isfinite(scores).all():

            raise ValueError(
                "Invalid reranker scores"
            )

        reranked = []

        for result, score in zip(
            candidates, scores
        ):

            item = dict(result)

            item["reranker_score"] = float(score)

            reranked.append(item)

        reranked.sort(

            key=lambda item: (

                -item["reranker_score"],

                -item.get("rrf_score", 0),

                item["chunk_id"]
            )
        )

        for rank, result in enumerate(
            reranked, start=1
        ):

            result["reranker_rank"] = rank

        elapsed_ms = (

            time.perf_counter() - start_time

        ) * 1000

        return {

            "results": reranked[:top_k],

            "candidate_count": len(candidates),

            "latency_ms": round(elapsed_ms, 2)
        }


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    reranker = AutomotiveReranker()

    query = "Advanced emergency braking systems"

    passages = [

        "AEBS detects collision risks and "
        "automatically initiates braking.",

        "Secondary braking performance "
        "following service brake failure.",

        "Technical specifications for vehicle "
        "paint and body colour."
    ]

    pairs = [
        (query, passage)
        for passage in passages
    ]

    scores = reranker.model.predict(pairs)

    print("\nRERANKER MODEL TEST")

    print("=" * 60)

    print("Device:", DEVICE)

    for passage, score in zip(passages, scores):

        print(f"{float(score):.4f} | {passage}")
