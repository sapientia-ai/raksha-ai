
import json
import csv

from pathlib import Path

from evaluation_metrics import evaluate_response

from retrieval_evaluator import aggregate_metrics


PROJECT_ROOT = Path(__file__).resolve().parents[1]

EVALUATION_DIR = PROJECT_ROOT / "data" / "evaluation"

TEST_MODE = True

SUFFIX = "_test" if TEST_MODE else ""

DATASET_FILE = (
    EVALUATION_DIR /
    f"retrieval_test_dataset_annotated{SUFFIX}.json"
)

REPORT_FILE = (
    EVALUATION_DIR /
    f"retrieval_evaluation_report{SUFFIX}.json"
)

OUTPUT_FILE = (
    EVALUATION_DIR /
    f"annotated_evaluation_report{SUFFIX}.json"
)

SUMMARY_FILE = (
    EVALUATION_DIR /
    f"annotated_evaluation_summary{SUFFIX}.csv"
)


def main():

    with DATASET_FILE.open(
        "r", encoding="utf-8"
    ) as file:

        dataset = json.load(file)

    with REPORT_FILE.open(
        "r", encoding="utf-8"
    ) as file:

        report = json.load(file)

    query_map = {
        item["id"]: item for item in dataset
    }

    top_k = report["top_k"]

    records = report["records"]

    missing_annotations = set()

    # Validate annotation coverage before scoring.

    for record in records:

        if record["status"] != "success":
            continue

        test_case = query_map[record["query_id"]]

        if record["query"] != test_case["query"]:
            raise ValueError(
                "Query text mismatch"
            )

        labels = test_case.get(
            "relevance_labels", {}
        )

        for result in record["response"]["results"][:top_k]:

            chunk_id = result["chunk_id"]

            if chunk_id not in labels:

                missing_annotations.add(
                    (record["query_id"], chunk_id)
                )

    if missing_annotations:

        raise ValueError(
            f"{len(missing_annotations)} "
            "retrieved query-passage pairs "
            "are missing human annotations"
        )

    # Recalculate metrics without running retrieval.

    for record in records:

        if record["status"] != "success":
            continue

        test_case = query_map[record["query_id"]]

        response = record["response"]

        record["metrics"] = evaluate_response(
            test_case,
            response,
            k=top_k
        )

    summary = aggregate_metrics(records)

    report["summary"] = summary

    report["human_annotations_applied"] = True

    with OUTPUT_FILE.open(
        "w", encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    rows = [
        {"method": method, **metrics}
        for method, metrics in summary.items()
    ]

    fieldnames = list(dict.fromkeys(
        key
        for row in rows
        for key in row
    ))

    with SUMMARY_FILE.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(rows)

    print("\nHUMAN-LABELLED RETRIEVAL EVALUATION")
    print("=" * 70)

    selected_metrics = [

        "avg_passage_precision_at_k",

        "avg_pooled_recall_at_k",

        "avg_passage_mrr",

        "avg_pooled_ndcg_at_k",

        "avg_passage_hit_rate",

        "avg_exact_clause_at_1",

        "avg_no_result_accuracy",

        "avg_judgement_coverage",

        "avg_latency_ms",

        "p95_latency_ms"
    ]

    for method, metrics in summary.items():

        print("\nMETHOD:", method)

        print(
            "Successful queries:",
            metrics["successful_queries"]
        )

        print(
            "Failed queries:",
            metrics["failed_queries"]
        )

        for key in selected_metrics:

            print(
                f"{key}:",
                metrics.get(key, "N/A")
            )

    print("\nReport:", OUTPUT_FILE)
    print("Summary:", SUMMARY_FILE)


if __name__ == "__main__":
    main()
