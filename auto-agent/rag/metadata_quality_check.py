
"""
Audit unrecognized AIS identifiers.

Read-only inspection of the embedding-ready dataset.
No changes to ChromaDB or embeddings.
"""

import json

from pathlib import Path
from collections import Counter

from metadata_utils import normalize_ais_code


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "arai_chunks_embedding_ready.jsonl"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "unrecognized_ais_metadata.json"
)


def main():

    stats = Counter()

    unrecognized_codes = Counter()

    affected_documents = {}


    with INPUT_FILE.open(
        "r", encoding="utf-8"
    ) as file:

        for line in file:

            if not line.strip():
                continue

            chunk = json.loads(line)

            metadata = chunk["metadata"]

            stats["total_chunks"] += 1

            ais_code = metadata.get("ais_code") or ""

            base_code = normalize_ais_code(ais_code)

            if base_code:

                stats["recognized"] += 1

                continue

            stats["unrecognized"] += 1

            unrecognized_codes[
                ais_code or "<EMPTY>"
            ] += 1

            document_id = (
                metadata.get("document_id")
                or metadata.get("filename")
                or chunk["chunk_id"]
            )

            if document_id not in affected_documents:

                affected_documents[document_id] = {

                    "document_id": document_id,

                    "ais_code": ais_code,

                    "title": metadata.get("title"),

                    "filename": metadata.get("filename"),

                    "source_url": metadata.get("source_url"),

                    "chunk_count": 0
                }

            affected_documents[
                document_id
            ]["chunk_count"] += 1


    print("\nMETADATA QUALITY SUMMARY")

    print("=" * 60)

    print("Total chunks:", stats["total_chunks"])

    print("Recognized:", stats["recognized"])

    print("Unrecognized:", stats["unrecognized"])

    print(
        "Unique unrecognized code values:",
        len(unrecognized_codes)
    )

    print(
        "Affected source documents:",
        len(affected_documents)
    )


    print("\nUNRECOGNIZED AIS CODE VALUES")

    print("=" * 60)

    for code, count in unrecognized_codes.most_common():

        print(f"{code!r}: {count} chunks")


    print("\nAFFECTED DOCUMENTS")

    print("=" * 60)

    documents = sorted(
        affected_documents.values(),
        key=lambda item: item["chunk_count"],
        reverse=True
    )

    for document in documents:

        print("\nAIS Code:", repr(document["ais_code"]))

        print("Title:", document["title"])

        print("Filename:", document["filename"])

        print("Affected chunks:", document["chunk_count"])


    report = {

        "summary": dict(stats),

        "unrecognized_codes": dict(unrecognized_codes),

        "affected_documents": documents
    }

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "w", encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nAudit report:", OUTPUT_FILE)


if __name__ == "__main__":

    main()
