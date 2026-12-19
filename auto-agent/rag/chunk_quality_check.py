
import json
from pathlib import Path
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "arai_chunks.jsonl"
)

distribution = Counter()
short_chunks = []
total_chunks = 0

with INPUT_FILE.open("r", encoding="utf-8") as file:

    for line in file:

        if not line.strip():
            continue

        chunk = json.loads(line)

        text = chunk["page_content"]
        length = len(text)

        total_chunks += 1

        if length < 10:
            distribution["1-9"] += 1

        elif length < 50:
            distribution["10-49"] += 1

        elif length < 100:
            distribution["50-99"] += 1

        elif length < 200:
            distribution["100-199"] += 1

        elif length < 400:
            distribution["200-399"] += 1

        elif length <= 800:
            distribution["400-800"] += 1

        else:
            distribution["Above 800"] += 1

        if length < 50 and len(short_chunks) < 20:

            short_chunks.append(chunk)


print("\nCHUNK SIZE DISTRIBUTION")
print("=" * 60)

for category in [
    "1-9",
    "10-49",
    "50-99",
    "100-199",
    "200-399",
    "400-800",
    "Above 800"
]:

    count = distribution[category]

    percentage = (
        count / total_chunks * 100
        if total_chunks else 0
    )

    print(
        f"{category:15}: "
        f"{count:8} ({percentage:.2f}%)"
    )


print("\nSAMPLE SHORT CHUNKS")
print("=" * 60)

for index, chunk in enumerate(short_chunks, start=1):

    metadata = chunk["metadata"]

    print(f"\nSample {index}")
    print("Text:", repr(chunk["page_content"]))
    print("Length:", len(chunk["page_content"]))
    print("AIS Code:", metadata.get("ais_code"))
    print("File Type:", metadata.get("file_type"))
    print("Page:", metadata.get("page_number"))
    print("Table:", metadata.get("table_number"))
    print("Filename:", metadata.get("filename"))
