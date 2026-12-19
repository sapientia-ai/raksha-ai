import json
from pathlib import Path
from collections import Counter

from preprocessing import identify_noise

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "arai_chunks.jsonl"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "noise_candidates.jsonl"
)

stats = Counter()

with INPUT_FILE.open("r", encoding="utf-8") as source, \
     OUTPUT_FILE.open("w", encoding="utf-8") as output:

    for line in source:

        if not line.strip():
            continue

        chunk = json.loads(line)

        stats["total_chunks"] += 1

        reason = identify_noise(
            chunk["page_content"],
            chunk["metadata"]
        )

        if reason:

            stats[reason] += 1
            stats["potential_noise"] += 1

            chunk["noise_reason"] = reason

            output.write(
                json.dumps(
                    chunk,
                    ensure_ascii=False
                ) + "\n"
            )

        else:

            stats["retained"] += 1


print("\nNOISE AUDIT SUMMARY")
print("=" * 60)

for key, value in stats.items():
    print(f"{key:30}: {value}")

print("\nNoise candidates saved to:")
print(OUTPUT_FILE)