
import csv
import json

from pathlib import Path
from collections import Counter


PROJECT_ROOT = Path(__file__).resolve().parents[1]

EVALUATION_DIR = PROJECT_ROOT / "data" / "evaluation"

TEST_MODE = True

SUFFIX = "_test" if TEST_MODE else ""

DATASET_FILE = (
    EVALUATION_DIR / "retrieval_test_dataset.json"
)

ANNOTATION_FILE = (
    EVALUATION_DIR /
    f"passage_annotation_pool{SUFFIX}.csv"
)

OUTPUT_FILE = (
    EVALUATION_DIR /
    f"retrieval_test_dataset_annotated{SUFFIX}.json"
)

def detect_csv_encoding(file_path):

    for encoding in ["utf-8-sig", "cp1252"]:

        try:
            file_path.read_text(encoding=encoding)
            return encoding

        except UnicodeDecodeError:
            continue

    raise ValueError(
        f"Unsupported CSV encoding: {file_path}"
    )

def main():

    with DATASET_FILE.open(
        "r", encoding="utf-8"
    ) as file:

        dataset = json.load(file)

    query_map = {
        item["id"]: item for item in dataset
    }

    grade_distribution = Counter()
    annotated_queries = set()
    seen_annotations = {}

    total_rows = 0
    imported = 0
    missing = 0
    duplicates = 0
    encoding = detect_csv_encoding(ANNOTATION_FILE)
    print("Detected CSV encoding:", encoding)
    with ANNOTATION_FILE.open(
        "r",
        encoding=encoding,
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        required_columns = {
            "query_id",
            "chunk_id",
            "relevance_grade"
        }

        if not required_columns.issubset(
            reader.fieldnames or []
        ):
            raise ValueError(
                "Required CSV columns are missing"
            )

        for row in reader:

            total_rows += 1

            query_id = row["query_id"].strip()
            chunk_id = row["chunk_id"].strip()
            grade_text = row["relevance_grade"].strip()

            if query_id not in query_map:
                raise ValueError(
                    f"Unknown query ID: {query_id}"
                )

            if not chunk_id:
                raise ValueError(
                    f"Missing chunk ID at row {total_rows}"
                )

            if not grade_text:
                missing += 1
                continue

            if grade_text not in {"0", "1", "2", "3"}:
                raise ValueError(
                    f"Invalid grade: {grade_text}"
                )

            grade = int(grade_text)

            key = (query_id, chunk_id)

            if key in seen_annotations:

                if seen_annotations[key] != grade:
                    raise ValueError(
                        f"Conflicting annotations: {key}"
                    )

                duplicates += 1
                continue

            seen_annotations[key] = grade

            labels = query_map[query_id].setdefault(
                "relevance_labels", {}
            )

            labels[chunk_id] = grade

            grade_distribution[grade] += 1
            annotated_queries.add(query_id)

            imported += 1

    if imported == 0:
        raise ValueError("No annotations imported")

    with OUTPUT_FILE.open(
        "w", encoding="utf-8"
    ) as file:

        json.dump(
            dataset,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nANNOTATION IMPORT SUMMARY")
    print("=" * 60)

    print("Total CSV rows:", total_rows)
    print("Imported annotations:", imported)
    print("Missing grades:", missing)
    print("Duplicate annotations:", duplicates)
    print("Annotated queries:", len(annotated_queries))

    print("\nGRADE DISTRIBUTION")

    for grade in range(4):

        count = grade_distribution[grade]
        percentage = count / imported * 100

        print(
            f"Grade {grade}: "
            f"{count} ({percentage:.2f}%)"
        )

    print("\nRelevant passages:",
          grade_distribution[2] +
          grade_distribution[3])

    print("Output file:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
