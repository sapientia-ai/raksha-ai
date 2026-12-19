
"""
Token-aware rechunking for oversized automotive
knowledge-base chunks.

Only oversized chunks are split.
Valid chunks remain unchanged.
"""

import json
import hashlib

from pathlib import Path
from collections import Counter

from langchain_text_splitters import (
    RecursiveCharacterTextSplitter
)

from embeddings import EmbeddingModel


# ==========================================================
# CONFIGURATION
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

INPUT_FILE = (
    PROCESSED_DIR / "arai_chunks_filtered.jsonl"
)

OUTPUT_FILE = (
    PROCESSED_DIR / "arai_chunks_embedding_ready.jsonl"
)

TARGET_TOKENS = 450

TOKEN_OVERLAP = 50


# ==========================================================
# GENERATE CHILD CHUNK ID
# ==========================================================

def generate_child_id(parent_id, index, text):

    identity = f"{parent_id}|{index}|{text}"

    return hashlib.sha256(
        identity.encode("utf-8")
    ).hexdigest()


# ==========================================================
# MAIN PIPELINE
# ==========================================================

def main():

    embedding_model = EmbeddingModel()

    tokenizer = embedding_model.model.tokenizer

    max_tokens = embedding_model.max_tokens

    # Count tokens without special tokens for splitting
    def token_length(text):

        return len(
            tokenizer.encode(
                text,
                add_special_tokens=False,
                truncation=False,
                verbose=False
            )
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=TARGET_TOKENS,
        chunk_overlap=TOKEN_OVERLAP,
        length_function=token_length,
        separators=[
            "\n\n",
            "\n",
            ". ",
            " ",
            ""
        ],
        keep_separator=True,
        strip_whitespace=False
    )

    stats = Counter()

    maximum_tokens = 0

    seen_ids = set()

    temp_file = OUTPUT_FILE.with_suffix(".tmp")

    try:

        with INPUT_FILE.open(
            "r", encoding="utf-8"
        ) as source, temp_file.open(
            "w", encoding="utf-8"
        ) as output:

            for line in source:

                if not line.strip():
                    continue

                chunk = json.loads(line)

                stats["input_chunks"] += 1

                text = chunk["page_content"]

                token_count = (
                    embedding_model.count_tokens(text)
                )

                # ------------------------------------------
                # Keep valid chunks unchanged
                # ------------------------------------------

                if token_count <= max_tokens:

                    output_chunks = [chunk]

                    stats["unchanged_chunks"] += 1

                # ------------------------------------------
                # Split oversized chunks
                # ------------------------------------------

                else:

                    stats["oversized_chunks"] += 1

                    parent_id = chunk["chunk_id"]

                    child_texts = splitter.split_text(text)

                    if not child_texts:
                        raise ValueError(
                            f"No children for {parent_id}"
                        )

                    output_chunks = []

                    for index, child_text in enumerate(
                        child_texts
                    ):

                        child_id = generate_child_id(
                            parent_id,
                            index,
                            child_text
                        )

                        child_metadata = {
                            **chunk["metadata"],

                            "chunk_id": child_id,

                            "parent_chunk_id": parent_id,

                            "child_chunk_index": index,

                            "total_child_chunks": len(
                                child_texts
                            ),

                            "chunk_size_chars": len(
                                child_text
                            ),

                            "chunking_strategy":
                                "token_aware_recursive",

                            "configured_chunk_size":
                                TARGET_TOKENS,

                            "configured_overlap":
                                TOKEN_OVERLAP,

                            "chunking_unit": "tokens"
                        }

                        output_chunks.append({
                            "chunk_id": child_id,

                            "page_content": child_text,

                            "metadata": child_metadata
                        })

                        stats["generated_child_chunks"] += 1

                # ------------------------------------------
                # Validate every output chunk
                # ------------------------------------------

                for item in output_chunks:

                    final_token_count = (
                        embedding_model.count_tokens(
                            item["page_content"]
                        )
                    )

                    if final_token_count > max_tokens:

                        raise ValueError(
                            "Chunk still exceeds token limit: "
                            f"{item['chunk_id']} | "
                            f"{final_token_count} tokens"
                        )

                    if item["chunk_id"] in seen_ids:

                        raise ValueError(
                            "Duplicate chunk ID: "
                            f"{item['chunk_id']}"
                        )

                    seen_ids.add(item["chunk_id"])

                    item["metadata"]["token_count"] = (
                        final_token_count
                    )

                    maximum_tokens = max(
                        maximum_tokens,
                        final_token_count
                    )

                    output.write(
                        json.dumps(
                            item,
                            ensure_ascii=False
                        ) + "\n"
                    )

                    stats["output_chunks"] += 1

        if not stats["output_chunks"]:
            raise ValueError("No output chunks generated")

        assert stats["input_chunks"] == (
            stats["unchanged_chunks"]
            + stats["oversized_chunks"]
        )

        assert stats["output_chunks"] == (
            stats["unchanged_chunks"]
            + stats["generated_child_chunks"]
        )

        temp_file.replace(OUTPUT_FILE)

    finally:

        temp_file.unlink(missing_ok=True)

    # ======================================================
    # SUMMARY
    # ======================================================

    print("\nTOKEN RECHUNKING SUMMARY")
    print("=" * 60)

    for key in [
        "input_chunks",
        "unchanged_chunks",
        "oversized_chunks",
        "generated_child_chunks",
        "output_chunks"
    ]:

        print(f"{key:30}: {stats[key]}")

    print(
        f"{'Maximum tokens':30}: "
        f"{maximum_tokens}"
    )

    print(
        f"{'Model token limit':30}: "
        f"{max_tokens}"
    )

    print(
        f"{'Remaining oversized chunks':30}: 0"
    )

    print("\nOutput file:", OUTPUT_FILE)


if __name__ == "__main__":

    main()
