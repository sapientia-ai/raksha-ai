
"""
Prepare the final chunk dataset for embedding generation.

Original chunks are preserved.
Excluded chunks are saved separately for auditability.
"""

import json

from pathlib import Path
from collections import Counter

from preprocessing import identify_noise


PROJECT_ROOT = Path(__file__).resolve().parents[1]

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

INPUT_FILE = PROCESSED_DIR / "arai_chunks.jsonl"

OUTPUT_FILE = PROCESSED_DIR / "arai_chunks_filtered.jsonl"

EXCLUDED_FILE = PROCESSED_DIR / "arai_chunks_excluded.jsonl"


# Configurable filtering policy
EXCLUSION_RULES = {
    "standalone_ais_identifier",
    "pagination_candidate"
}


def main():

    stats = Counter()

    with INPUT_FILE.open("r", encoding="utf-8") as source, \
         OUTPUT_FILE.open("w", encoding="utf-8") as retained, \
         EXCLUDED_FILE.open("w", encoding="utf-8") as excluded:

        for line in source:

            if not line.strip():
                continue

            chunk = json.loads(line)

            stats["total_chunks"] += 1

            reason = identify_noise(
                chunk["page_content"],
                chunk["metadata"]
            )

            if reason in EXCLUSION_RULES:

                stats["excluded_chunks"] += 1
                stats[reason] += 1

                chunk["exclusion_reason"] = reason

                excluded.write(
                    json.dumps(
                        chunk,
                        ensure_ascii=False
                    ) + "\n"
                )

            else:

                stats["retained_chunks"] += 1

                if reason == "numeric_only":
                    stats["numeric_chunks_preserved"] += 1

                retained.write(
                    json.dumps(
                        chunk,
                        ensure_ascii=False
                    ) + "\n"
                )

    assert stats["total_chunks"] == (
        stats["retained_chunks"]
        + stats["excluded_chunks"]
    )

    print("\n" + "=" * 60)
    print("CHUNK FILTERING SUMMARY")
    print("=" * 60)

    for key, value in stats.items():
        print(f"{key:30}: {value}")

    print("\nFiltered dataset:", OUTPUT_FILE)

    print("Excluded chunks:", EXCLUDED_FILE)


if __name__ == "__main__":

    main()
