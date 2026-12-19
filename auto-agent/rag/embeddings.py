
"""
Local embedding generation for automotive standards.
"""

from performance_timing import timed, timed_call

import logging

import torch
import numpy as np

from sentence_transformers import SentenceTransformer


# ==========================================================
# CONFIGURATION
# ==========================================================

MODEL_NAME = "BAAI/bge-small-en-v1.5"

BATCH_SIZE = 16

QUERY_PREFIX = (
    "Represent this sentence for searching "
    "relevant passages: "
)

DEVICE = (
    "cuda"
    if torch.cuda.is_available()
    else "cpu"
)

logger = logging.getLogger(__name__)


# ==========================================================
# EMBEDDING MODEL
# ==========================================================

class EmbeddingModel:

    @timed('embedding.initialize')
    def __init__(self):

        logger.info(
            "Loading embedding model: %s",
            MODEL_NAME
        )

        self.model = SentenceTransformer(
            MODEL_NAME,
            device=DEVICE,
            trust_remote_code=False
        )

        self.dimension = (
            self.model.get_sentence_embedding_dimension()
        )

        self.max_tokens = self.model.max_seq_length

        logger.info("Device: %s", DEVICE)

        logger.info(
            "Embedding dimensions: %s",
            self.dimension
        )

        logger.info(
            "Maximum input tokens: %s",
            self.max_tokens
        )


    def embed_documents(
        self,
        texts: list[str],
        batch_size: int = BATCH_SIZE
    ) -> np.ndarray:

        return self.model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False
        )


    def embed_query(
        self,
        query: str
    ) -> np.ndarray:

        return self.model.encode(
            QUERY_PREFIX + query,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False
        )


    def count_tokens(self, text: str) -> int:

        tokens = self.model.tokenizer(
            text,
            add_special_tokens=True,
            truncation=False,
            verbose=False
        )

        return len(tokens["input_ids"])


# ==========================================================
# SMOKE TEST
# ==========================================================

if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    embedding_model = EmbeddingModel()

    sample_documents = [
        "Vehicle braking performance requirements.",
        "Emergency braking system test procedure.",
        "Vehicle paint colour specifications."
    ]

    query = "Automotive brake safety testing"

    document_vectors = (
        embedding_model.embed_documents(
            sample_documents
        )
    )

    query_vector = (
        embedding_model.embed_query(query)
    )

    # Dot product equals cosine similarity
    # for normalized vectors
    scores = document_vectors @ query_vector

    print("\nEMBEDDING MODEL TEST")
    print("=" * 60)

    print("Device:", DEVICE)

    print(
        "Document embedding shape:",
        document_vectors.shape
    )

    print(
        "Query embedding shape:",
        query_vector.shape
    )

    print(
        "Sample vector:",
        document_vectors[0][:10]
    )

    print("\nSIMILARITY SCORES")

    for document, score in zip(
        sample_documents, scores
    ):

        print(f"{score:.4f} | {document}")

