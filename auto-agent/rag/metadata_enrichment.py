
"""
Enrich existing ChromaDB records with normalized
AIS identifiers without regenerating embeddings.
"""

import json

from collections import Counter

from vector_store import (
    AutomotiveVectorStore,
    load_chunks,
    batched
)

from metadata_utils import normalize_ais_code


BATCH_SIZE = 256


def main():

    vector_store = AutomotiveVectorStore()

    collection = vector_store.collection

    initial_count = collection.count()

    stats = Counter()

    code_counts = Counter()

    for batch in batched(
        load_chunks(),
        BATCH_SIZE
    ):

        ids = [
            chunk["chunk_id"]
            for chunk in batch
        ]

        existing = collection.get(
            ids=ids,
            include=["metadatas"]
        )

        metadata_by_id = dict(
            zip(
                existing["ids"],
                existing["metadatas"]
            )
        )

        update_ids = []

        update_metadata = []

        for chunk in batch:

            stats["processed"] += 1

            chunk_id = chunk["chunk_id"]

            if chunk_id not in metadata_by_id:

                raise ValueError(
                    f"Missing indexed chunk: {chunk_id}"
                )

            metadata = dict(
                metadata_by_id[chunk_id] or {}
            )

            ais_code = metadata.get(
                "ais_code", ""
            )

            base_code = normalize_ais_code(
                ais_code
            )

            if not base_code:

                stats["unrecognized"] += 1

                continue

            code_counts[base_code] += 1

            if (
                metadata.get("ais_base_code")
                == base_code
            ):

                stats["already_enriched"] += 1

                continue

            metadata["ais_base_code"] = base_code

            update_ids.append(chunk_id)

            update_metadata.append(metadata)

        if update_ids:

            collection.update(
                ids=update_ids,
                metadatas=update_metadata
            )

            stats["updated"] += len(update_ids)

        print(
            f"Processed: "
            f"{stats['processed']}/{initial_count}"
            f" | Updated: {stats['updated']}",
            end="\r"
        )

    final_count = collection.count()

    if final_count != initial_count:

        raise ValueError(
            "Collection count changed unexpectedly"
        )

    print("\n\nMETADATA ENRICHMENT SUMMARY")

    print("=" * 60)

    print("Initial vector count:", initial_count)

    print("Final vector count:", final_count)

    print("Processed:", stats["processed"])

    print("Updated:", stats["updated"])

    print(
        "Already enriched:",
        stats["already_enriched"]
    )

    print(
        "Unrecognized AIS codes:",
        stats["unrecognized"]
    )

    print(
        "Unique normalized AIS codes:",
        len(code_counts)
    )

    print("\nSAMPLE STANDARD COUNTS")

    for code in [
        "AIS-007",
        "AIS-002",
        "AIS-143",
        "AIS-150"
    ]:

        print(
            f"{code}: {code_counts[code]} chunks"
        )

    print("\nMetadata verification")

    result = collection.get(
        where={"ais_base_code": "AIS-007"},
        limit=3,
        include=["metadatas"]
    )

    for metadata in result["metadatas"]:

        print(
            json.dumps(
                {
                    "ais_code":
                        metadata.get("ais_code"),
                    "ais_base_code":
                        metadata.get("ais_base_code"),
                    "title":
                        metadata.get("title")
                },
                indent=2
            )
        )


if __name__ == "__main__":

    main()
