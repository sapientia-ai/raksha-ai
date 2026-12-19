
"""
Validate token lengths and benchmark embedding speed
using the actual ARAI knowledge base.
"""

import json
import time
import random
import math

from pathlib import Path
from statistics import mean

import numpy as np
import torch

from embeddings import EmbeddingModel, DEVICE


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "arai_chunks_embedding_ready.jsonl"
)

SAMPLE_SIZE = 256

BATCH_SIZES = [16, 32, 64]


def main():

    embedding_model = EmbeddingModel()

    with INPUT_FILE.open(
        "r", encoding="utf-8"
    ) as file:

        records = [
            json.loads(line)
            for line in file
            if line.strip()
        ]

    if not records:
        raise ValueError("No chunks found")

    total_chunks = len(records)

    token_lengths = []

    oversized_chunks = []

    print("\nValidating token lengths...")

    for record in records:

        token_count = (
            embedding_model.count_tokens(
                record["page_content"]
            )
        )

        token_lengths.append(token_count)

        if token_count > embedding_model.max_tokens:

            oversized_chunks.append({
                "chunk_id": record["chunk_id"],
                "token_count": token_count,
                "metadata": record["metadata"]
            })


    print("\nTOKEN VALIDATION SUMMARY")
    print("=" * 60)

    print("Total chunks:", total_chunks)

    print("Minimum tokens:", min(token_lengths))

    print("Maximum tokens:", max(token_lengths))

    print(
        "Average tokens:",
        round(mean(token_lengths), 2)
    )

    print(
        "95th percentile:",
        round(np.percentile(token_lengths, 95), 2)
    )

    print(
        "Model token limit:",
        embedding_model.max_tokens
    )

    print(
        "Oversized chunks:",
        len(oversized_chunks)
    )

    if oversized_chunks:

        output_file = INPUT_FILE.parent / (
            "oversized_chunks.jsonl"
        )

        with output_file.open(
            "w", encoding="utf-8"
        ) as output:

            for record in oversized_chunks:

                output.write(
                    json.dumps(
                        record,
                        ensure_ascii=False
                    ) + "\n"
                )

        print(
            "Oversized chunk report:",
            output_file
        )

        print(
            "Resolve oversized chunks "
            "before full indexing."
        )

        return


    # Reproducible random sample
    rng = random.Random(42)

    sample_records = rng.sample(
        records,
        min(SAMPLE_SIZE, total_chunks)
    )

    sample_texts = [
        record["page_content"]
        for record in sample_records
    ]

    # Warm up model
    embedding_model.embed_documents(
        sample_texts[:8],
        batch_size=8
    )

    print("\nEMBEDDING BENCHMARK")
    print("=" * 60)

    print("Device:", DEVICE)

    print("Sample chunks:", len(sample_texts))

    for batch_size in BATCH_SIZES:

        try:

            if DEVICE == "cuda":
                torch.cuda.synchronize()

            start_time = time.perf_counter()

            vectors = (
                embedding_model.embed_documents(
                    sample_texts,
                    batch_size=batch_size
                )
            )

            if DEVICE == "cuda":
                torch.cuda.synchronize()

            elapsed = (
                time.perf_counter() - start_time
            )

            speed = len(sample_texts) / elapsed

            estimated_minutes = (
                total_chunks / speed / 60
            )

            print(f"\nBatch size: {batch_size}")

            print("Vector shape:", vectors.shape)

            print(
                "Time taken:",
                round(elapsed, 2),
                "seconds"
            )

            print(
                "Chunks per second:",
                round(speed, 2)
            )

            print(
                "Estimated full embedding time:",
                round(estimated_minutes, 2),
                "minutes"
            )

            print(
                "Total batches:",
                math.ceil(total_chunks / batch_size)
            )

            print(
                "All vectors finite:",
                np.isfinite(vectors).all()
            )

            print(
                "Average vector norm:",
                round(
                    float(
                        np.linalg.norm(
                            vectors, axis=1
                        ).mean()
                    ),
                    4
                )
            )

            del vectors

        except RuntimeError as error:

            print(
                f"Batch size {batch_size} failed:",
                error
            )

            if DEVICE == "cuda":
                torch.cuda.empty_cache()


if __name__ == "__main__":

    main()
