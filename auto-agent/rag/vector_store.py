
"""
Persistent ChromaDB vector store for automotive standards.

Supports batch indexing, resume capability,
metadata preservation and semantic search.
"""

from performance_timing import timed, timed_call

import json
import time
import hashlib
import logging

from pathlib import Path
from itertools import islice

import chromadb
import numpy as np

from embeddings import EmbeddingModel, MODEL_NAME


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

CHROMA_DIR = (
    PROJECT_ROOT
    / "vector_store"
    / "chroma_db"
)

COLLECTION_NAME = "arai_automotive_standards"

EMBEDDING_BATCH_SIZE = 16

INDEX_BATCH_SIZE = 256

EXPECTED_DIMENSION = 384

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# ==========================================================
# DATASET UTILITIES
# ==========================================================

def calculate_file_hash(file_path):

    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:

        for block in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):

            sha256.update(block)

    return sha256.hexdigest()


def load_chunks():

    with INPUT_FILE.open(
        "r", encoding="utf-8"
    ) as file:

        for line in file:

            if line.strip():

                yield json.loads(line)


def batched(iterator, batch_size):

    iterator = iter(iterator)

    while True:

        batch = list(
            islice(iterator, batch_size)
        )

        if not batch:
            break

        yield batch


def sanitize_metadata(metadata):

    """
    Convert metadata into ChromaDB-compatible values.
    """

    clean_metadata = {}

    for key, value in metadata.items():

        if value is None:
            continue

        if isinstance(
            value, (str, int, float, bool)
        ):

            clean_metadata[key] = value

        else:

            clean_metadata[key] = json.dumps(
                value,
                ensure_ascii=False
            )

    return clean_metadata


# ==========================================================
# VECTOR STORE
# ==========================================================

class AutomotiveVectorStore:

    @timed('vector_store.initialize')
    def __init__(self):

        CHROMA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        self.embedding_model = EmbeddingModel()

        if (
            self.embedding_model.dimension
            != EXPECTED_DIMENSION
        ):

            raise ValueError(
                "Unexpected embedding dimension"
            )

        self.client = chromadb.PersistentClient(
            path=str(CHROMA_DIR)
        )

        self.dataset_hash = calculate_file_hash(
            INPUT_FILE
        )

        expected_metadata = {
            "hnsw:space": "cosine",
            "embedding_model": MODEL_NAME,
            "embedding_dimension": EXPECTED_DIMENSION,
            "dataset_sha256": self.dataset_hash,
            "normalized_embeddings": True
        }

        self.collection = (
            self.client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata=expected_metadata,
                embedding_function=None
            )
        )

        actual_metadata = (
            self.collection.metadata or {}
        )

        for key, expected_value in (
            expected_metadata.items()
        ):

            if (
                actual_metadata.get(key)
                != expected_value
            ):

                raise ValueError(
                    f"Collection mismatch: {key}. "
                    "Use a new collection or rebuild "
                    "the existing index explicitly."
                )

        logger.info(
            "Collection: %s",
            COLLECTION_NAME
        )

        logger.info(
            "Existing vectors: %s",
            self.collection.count()
        )


    # ======================================================
    # INDEX DOCUMENTS
    # ======================================================

    def index_documents(self):

        total_chunks = sum(
            1 for _ in load_chunks()
        )

        if total_chunks == 0:

            raise ValueError("Empty dataset")

        processed = 0

        newly_indexed = 0

        skipped = 0

        start_time = time.perf_counter()

        for batch in batched(
            load_chunks(),
            INDEX_BATCH_SIZE
        ):

            batch_ids = [
                item["chunk_id"]
                for item in batch
            ]

            # Check already indexed chunks
            existing = self.collection.get(
                ids=batch_ids,
                include=[]
            )

            existing_ids = set(
                existing["ids"]
            )

            pending = [
                item
                for item in batch
                if item["chunk_id"]
                not in existing_ids
            ]

            skipped += (
                len(batch) - len(pending)
            )

            if pending:

                ids = [
                    item["chunk_id"]
                    for item in pending
                ]

                texts = [
                    item["page_content"]
                    for item in pending
                ]

                metadatas = [
                    sanitize_metadata(
                        item["metadata"]
                    )
                    for item in pending
                ]

                # Protect against silent truncation
                for text in texts:

                    token_count = (
                        self.embedding_model
                        .count_tokens(text)
                    )

                    if (
                        token_count
                        > self.embedding_model.max_tokens
                    ):

                        raise ValueError(
                            "Oversized input detected"
                        )

                vectors = (
                    self.embedding_model
                    .embed_documents(
                        texts,
                        batch_size=EMBEDDING_BATCH_SIZE
                    )
                )

                expected_shape = (
                    len(pending),
                    EXPECTED_DIMENSION
                )

                if vectors.shape != expected_shape:

                    raise ValueError(
                        f"Invalid vector shape: "
                        f"{vectors.shape}"
                    )

                if not np.isfinite(vectors).all():

                    raise ValueError(
                        "Non-finite embedding values"
                    )

                norms = np.linalg.norm(
                    vectors, axis=1
                )

                if not np.allclose(
                    norms, 1.0, atol=1e-4
                ):

                    raise ValueError(
                        "Embeddings are not normalized"
                    )

                self.collection.upsert(
                    ids=ids,
                    documents=texts,
                    embeddings=vectors.tolist(),
                    metadatas=metadatas
                )

                newly_indexed += len(pending)

            processed += len(batch)

            elapsed = (
                time.perf_counter() - start_time
            )

            speed = processed / max(
                elapsed, 0.001
            )

            remaining_seconds = (
                total_chunks - processed
            ) / speed

            logger.info(
                "Progress: %s/%s (%.2f%%) | "
                "New: %s | Skipped: %s | "
                "ETA: %.1f min",
                processed,
                total_chunks,
                processed / total_chunks * 100,
                newly_indexed,
                skipped,
                remaining_seconds / 60
            )

        final_count = self.collection.count()

        if final_count != total_chunks:

            raise ValueError(
                f"Index count mismatch: "
                f"{final_count} != {total_chunks}"
            )

        print("\nVECTOR INDEXING SUMMARY")

        print("=" * 60)

        print("Input chunks:", total_chunks)

        print("Newly indexed:", newly_indexed)

        print("Skipped existing:", skipped)

        print("Final vector count:", final_count)

        print(
            "Embedding dimension:",
            EXPECTED_DIMENSION
        )

        print(
            "Total time (minutes):",
            round(
                (time.perf_counter() - start_time)
                / 60,
                2
            )
        )

        print("Collection:", COLLECTION_NAME)

        print("Storage path:", CHROMA_DIR)


    # ======================================================
    # SEMANTIC SEARCH
    # ======================================================

    
    def search(self, query, top_k=5, where=None):

        if not query.strip():
            raise ValueError("Empty search query")

        if top_k < 1:
            raise ValueError("top_k must be positive")

        count = self.collection.count()

        if count == 0:
            raise ValueError("Collection is empty")

        query_vector = (
            self.embedding_model.embed_query(query)
        )

        query_parameters = {
            "query_embeddings": [
                query_vector.tolist()
            ],
            "n_results": min(top_k, count),
            "include": [
                "documents",
                "metadatas",
                "distances"
            ]
        }

        # Apply optional metadata constraints
        if where is not None:
            query_parameters["where"] = where

        results = self.collection.query(
            **query_parameters
        )

        formatted_results = []

        for index, chunk_id in enumerate(
            results["ids"][0]
        ):

            distance = float(
                results["distances"][0][index]
            )

            formatted_results.append({

                "chunk_id": chunk_id,

                "page_content":
                    results["documents"][0][index],

                "metadata":
                    results["metadatas"][0][index],

                "cosine_distance": distance,

                "similarity_score": 1 - distance
            })

        return formatted_results


# ==========================================================
# MAIN
# ==========================================================

if __name__ == "__main__":

    vector_store = AutomotiveVectorStore()

    vector_store.index_documents()
