
"""
Document chunking pipeline for the ARAI knowledge base.

Input:
    data/processed/arai_documents.jsonl

Output:
    data/processed/arai_chunks.jsonl
"""

import json
import hashlib
import logging

from pathlib import Path
from collections import Counter
from statistics import mean

from langchain_text_splitters import (
    RecursiveCharacterTextSplitter
)

from preprocessing import clean_text, is_valid_text


# ==========================================================
# CONFIGURATION
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

INPUT_FILE = PROCESSED_DIR / "arai_documents.jsonl"

OUTPUT_FILE = PROCESSED_DIR / "arai_chunks.jsonl"

CHUNK_SIZE = 800
CHUNK_OVERLAP = 120


# ==========================================================
# LOGGING
# ==========================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# ==========================================================
# TEXT SPLITTER
# ==========================================================

splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    length_function=len,
    separators=[
        "\n\n",
        "\n",
        ". ",
        " ",
        ""
    ],
    keep_separator=True
)


# ==========================================================
# LOAD EXTRACTED DOCUMENTS
# ==========================================================

def load_extracted_documents():

    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Input file not found: {INPUT_FILE}"
        )

    with INPUT_FILE.open(
        "r", encoding="utf-8"
    ) as file:

        for line_number, line in enumerate(
            file, start=1
        ):

            if not line.strip():
                continue

            try:

                yield json.loads(line)

            except json.JSONDecodeError as error:

                logger.error(
                    "Invalid JSON at line %s: %s",
                    line_number,
                    error
                )

                raise


# ==========================================================
# TABLE-AWARE CHUNKING
# ==========================================================

def split_table(text):

    rows = [
        row.strip()
        for row in text.splitlines()
        if row.strip()
    ]

    chunks = []
    current_rows = []

    for row in rows:

        candidate = "\n".join(
            current_rows + [row]
        )

        if len(candidate) <= CHUNK_SIZE:

            current_rows.append(row)

        else:

            if current_rows:

                chunks.append(
                    "\n".join(current_rows)
                )

                current_rows = []

            # Handle an exceptionally long row
            if len(row) > CHUNK_SIZE:

                chunks.extend(
                    splitter.split_text(row)
                )

            else:

                current_rows = [row]

    if current_rows:

        chunks.append(
            "\n".join(current_rows)
        )

    return chunks


# ==========================================================
# GENERATE UNIQUE CHUNK ID
# ==========================================================

def generate_chunk_id(
    metadata,
    chunk_index,
    chunk_text
):

    identity = {
        "document_id": metadata.get("document_id"),
        "ais_code": metadata.get("ais_code"),
        "filename": metadata.get("filename"),
        "page_number": metadata.get("page_number"),
        "section_type": metadata.get("section_type"),
        "table_number": metadata.get("table_number"),
        "sheet_name": metadata.get("sheet_name"),
        "chunk_index": chunk_index,
        "text": chunk_text
    }

    raw = json.dumps(
        identity,
        sort_keys=True,
        ensure_ascii=False
    )

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


# ==========================================================
# CHUNK INDIVIDUAL DOCUMENT
# ==========================================================

def chunk_document(record):

    text = clean_text(
        record.get("page_content", "")
    )

    metadata = record.get("metadata", {})

    if not is_valid_text(text):
        return []

    # Select chunking strategy
    if (
        metadata.get("section_type") == "table"
        or metadata.get("file_type") == "Excel"
    ):

        texts = split_table(text)

        strategy = "row_aware"

    else:

        texts = splitter.split_text(text)

        strategy = "recursive"

    texts = [
        chunk.strip()
        for chunk in texts
        if is_valid_text(chunk)
    ]

    chunks = []

    for index, chunk_text in enumerate(texts):

        chunk_id = generate_chunk_id(
            metadata,
            index,
            chunk_text
        )

        chunk_metadata = {
            **metadata,
            "chunk_id": chunk_id,
            "chunk_index": index,
            "total_chunks_in_unit": len(texts),
            "chunk_size_chars": len(chunk_text),
            "chunking_strategy": strategy,
            "configured_chunk_size": CHUNK_SIZE,
            "configured_overlap": (
                CHUNK_OVERLAP
                if strategy == "recursive"
                else 0
            )
        }

        chunks.append({
            "chunk_id": chunk_id,
            "page_content": chunk_text,
            "metadata": chunk_metadata
        })

    return chunks


# ==========================================================
# MAIN PIPELINE
# ==========================================================

def main():

    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    stats = Counter()

    format_counts = Counter()

    chunk_lengths = []

    samples = {}

    seen_ids = set()

    temp_file = OUTPUT_FILE.with_suffix(".tmp")

    try:

        with temp_file.open(
            "w", encoding="utf-8"
        ) as output:

            for record in load_extracted_documents():

                stats["document_units"] += 1

                chunks = chunk_document(record)

                if not chunks:

                    stats["empty_units"] += 1

                    continue

                for chunk in chunks:

                    chunk_id = chunk["chunk_id"]

                    if chunk_id in seen_ids:

                        stats["duplicate_chunks"] += 1

                        continue

                    seen_ids.add(chunk_id)

                    output.write(
                        json.dumps(
                            chunk,
                            ensure_ascii=False
                        ) + "\n"
                    )

                    stats["total_chunks"] += 1

                    chunk_lengths.append(
                        len(chunk["page_content"])
                    )

                    file_type = chunk["metadata"].get(
                        "file_type", "Unknown"
                    )

                    format_counts[file_type] += 1

                    # Preserve one sample per format
                    sample_key = (
                        file_type,
                        chunk["metadata"].get(
                            "section_type", "text"
                        )
                    )

                    if sample_key not in samples:
                        samples[sample_key] = chunk

        if not chunk_lengths:
            raise ValueError("No valid chunks generated")

        temp_file.replace(OUTPUT_FILE)

    finally:

        temp_file.unlink(missing_ok=True)

    # ======================================================
    # SUMMARY
    # ======================================================

    print("\n" + "=" * 60)
    print("CHUNKING SUMMARY")
    print("=" * 60)

    for key in [
        "document_units",
        "empty_units",
        "duplicate_chunks",
        "total_chunks"
    ]:

        print(f"{key:25}: {stats[key]}")

    print(
        f"{'Minimum chunk size':25}: "
        f"{min(chunk_lengths)}"
    )

    print(
        f"{'Maximum chunk size':25}: "
        f"{max(chunk_lengths)}"
    )

    print(
        f"{'Average chunk size':25}: "
        f"{mean(chunk_lengths):.2f}"
    )

    print("\nCHUNKS BY FILE TYPE")

    for file_type, count in format_counts.items():

        print(f"{file_type:25}: {count}")

    # ======================================================
    # DISPLAY SAMPLE CHUNKS
    # ======================================================

    for sample_key, sample in samples.items():

        print("\n" + "=" * 60)
        print(f"SAMPLE CHUNK: {sample_key}")
        print("=" * 60)

        print(sample["page_content"])

        print("\nMETADATA:")

        print(
            json.dumps(
                sample["metadata"],
                indent=4,
                ensure_ascii=False
            )
        )

    logger.info(
        "Chunks saved to: %s",
        OUTPUT_FILE
    )


if __name__ == "__main__":

    main()
