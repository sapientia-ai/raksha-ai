
"""
Formal evaluation of the automotive
investigation SQL repository.
"""

import csv
import json
import hashlib

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from database.db_config import (
    PROJECT_ROOT,
    DATABASE_PATH
)

from database.issue_repository import (
    AutomotiveIssueRepository,
    REPOSITORY_VERSION
)

from database.repository_schemas import (
    IssueSearchInput
)

from database.repository_metrics import (
    calculate_retrieval_metrics,
    aggregate_metrics,
    METRICS_VERSION
)


EVALUATOR_VERSION = "1.0.0"

EVALUATION_DIR = (
    PROJECT_ROOT / "data" / "evaluation"
)

DATASET_FILE = (
    EVALUATION_DIR / "sql_retrieval_dataset.json"
)

REPORT_FILE = (
    EVALUATION_DIR / "sql_retrieval_report.json"
)

SUMMARY_FILE = (
    EVALUATION_DIR / "sql_retrieval_summary.csv"
)


# ==========================================
# 1. LOAD BENCHMARK DATASET
# ==========================================

def load_benchmark():

    if not DATASET_FILE.is_file():

        raise FileNotFoundError(
            f"Benchmark not found: {DATASET_FILE}"
        )

    content = DATASET_FILE.read_bytes()

    dataset = json.loads(content)

    dataset_hash = hashlib.sha256(
        content
    ).hexdigest()

    if not isinstance(dataset, list) or not dataset:

        raise ValueError(
            "Benchmark must be a nonempty list."
        )

    query_ids = set()

    required_fields = {
        "query_id",
        "category",
        "query",
        "filters",
        "expected_ids"
    }

    for item in dataset:

        if not required_fields.issubset(item):

            raise ValueError(
                f"Missing benchmark fields: {item}"
            )

        query_id = item["query_id"]

        if query_id in query_ids:

            raise ValueError(
                f"Duplicate query ID: {query_id}"
            )

        query_ids.add(query_id)

        IssueSearchInput.model_validate(
            item["filters"]
        )

        expected = item["expected_ids"]

        if (
            not isinstance(expected, list)
            or not all(
                isinstance(value, str)
                for value in expected
            )
        ):

            raise ValueError(
                f"Invalid expected IDs: {query_id}"
            )

        if len(expected) != len(set(expected)):

            raise ValueError(
                f"Duplicate expected IDs: {query_id}"
            )

    return dataset, dataset_hash


# ==========================================
# 2. EVALUATE ONE QUERY
# ==========================================

def evaluate_query(repository, test):

    record = {

        "query_id": test["query_id"],

        "category": test["category"],

        "query": test["query"],

        "filters": test["filters"],

        "expected_ids": test["expected_ids"],

        "expected_count": len(
            test["expected_ids"]
        )
    }

    try:

        # Retrieve all matches in the
        # current 50-case benchmark.
        #
        # Pagination is evaluated separately
        # in repository unit tests.

        filters = dict(test["filters"])

        filters["limit"] = 50

        filters["offset"] = 0

        response = repository.search(
            filters
        )

        retrieved_ids = [

            case["case_id"]

            for case in response["results"]
        ]

        if response["has_more"]:

            raise RuntimeError(
                "Benchmark result exceeds "
                "the configured retrieval limit."
            )

        metrics = calculate_retrieval_metrics(

            expected_ids=test["expected_ids"],

            retrieved_ids=retrieved_ids
        )

        record.update({

            "execution_status": "success",

            "retrieval_status": response["status"],

            "retrieved_ids": retrieved_ids,

            "retrieved_count": len(retrieved_ids),

            "total_matches": response["total_matches"],

            "count_correct": (
                response["total_matches"]
                == len(test["expected_ids"])
            ),

            "latency_ms": response["latency_ms"],

            "error": None,

            **metrics
        })

    except Exception as error:

        record.update({

            "execution_status": "error",

            "retrieval_status": None,

            "retrieved_ids": [],

            "retrieved_count": None,

            "total_matches": None,

            "count_correct": False,

            "exact_match": False,

            "no_result_correct": None,

            "latency_ms": None,

            "error": (
                f"{type(error).__name__}: {error}"
            )
        })

    return record


# ==========================================
# 3. CATEGORY-WISE EVALUATION
# ==========================================

def evaluate_categories(records):

    categories = sorted({
        record["category"]
        for record in records
    })

    return {

        category: aggregate_metrics([

            record

            for record in records

            if record["category"] == category
        ])

        for category in categories
    }


# ==========================================
# 4. SAVE REPORTS
# ==========================================

def save_json_report(report):

    REPORT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_file = REPORT_FILE.with_suffix(
        ".json.tmp"
    )

    try:

        temporary_file.write_text(

            json.dumps(
                report,
                indent=4,
                ensure_ascii=False
            ),

            encoding="utf-8"
        )

        temporary_file.replace(
            REPORT_FILE
        )

    finally:

        temporary_file.unlink(
            missing_ok=True
        )


def save_csv_report(records):

    fields = [

        "query_id",
        "category",
        "query",
        "execution_status",
        "expected_count",
        "retrieved_count",
        "total_matches",
        "precision",
        "recall",
        "f1_score",
        "exact_match",
        "count_correct",
        "duplicate_count",
        "latency_ms",
        "missing_ids",
        "unexpected_ids",
        "error"
    ]

    temporary_file = SUMMARY_FILE.with_suffix(
        ".csv.tmp"
    )

    try:

        with temporary_file.open(

            "w",

            encoding="utf-8-sig",

            newline=""

        ) as file:

            writer = csv.DictWriter(

                file,

                fieldnames=fields,

                extrasaction="ignore"
            )

            writer.writeheader()

            for record in records:

                row = dict(record)

                for key in [
                    "missing_ids",
                    "unexpected_ids"
                ]:

                    row[key] = ", ".join(
                        record.get(key, [])
                    )

                writer.writerow(row)

        temporary_file.replace(
            SUMMARY_FILE
        )

    finally:

        temporary_file.unlink(
            missing_ok=True
        )


# ==========================================
# 5. MAIN EVALUATION
# ==========================================

def main():

    dataset, dataset_hash = load_benchmark()

    repository = AutomotiveIssueRepository(
        DATABASE_PATH
    )

    database_case_count = (
        repository.count_cases()
    )

    synthetic_case_count = (
        repository.count_cases({
            "source_type": "synthetic"
        })
    )

    if (
        database_case_count != 50
        or synthetic_case_count != 50
    ):

        raise RuntimeError(
            "This benchmark requires the original "
            "50-case synthetic database."
        )

    print("=" * 70)

    print("AUTOMOTIVE SQL RETRIEVAL EVALUATION")

    print("=" * 70)

    print(
        "Database cases:",
        database_case_count
    )

    print(
        "Benchmark queries:",
        len(dataset)
    )

    # Warm-up query, excluded from metrics.

    repository.search({"limit": 1})

    records = []

    for test in dataset:

        record = evaluate_query(
            repository,
            test
        )

        records.append(record)

        passed = (

            record["execution_status"] == "success"

            and record["exact_match"]

            and record["count_correct"]

            and record.get("duplicate_count") == 0
        )

        status = "PASS" if passed else "FAIL"

        print(
            f'{record["query_id"]} | '
            f'{status} | '
            f'Expected: {record["expected_count"]} | '
            f'Retrieved: {record["retrieved_count"]} | '
            f'Latency: {record["latency_ms"]} ms'
        )

        if not passed:

            print(
                "Missing:",
                record.get("missing_ids", [])
            )

            print(
                "Unexpected:",
                record.get("unexpected_ids", [])
            )

            print(
                "Error:",
                record.get("error")
            )

    summary = aggregate_metrics(
        records
    )

    acceptance_passed = (

        summary["execution_success_rate"] == 1.0

        and summary["exact_match_accuracy"] == 1.0

        and summary["count_accuracy"] == 1.0

        and summary["no_result_accuracy"] == 1.0

        and summary["total_duplicate_results"] == 0
    )

    report = {

        "evaluator_version": EVALUATOR_VERSION,

        "repository_version": REPOSITORY_VERSION,

        "metrics_version": METRICS_VERSION,

        "evaluated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "database_path": str(DATABASE_PATH),

        "database_case_count": database_case_count,

        "synthetic_case_count": synthetic_case_count,

        "benchmark_sha256": dataset_hash,

        "benchmark_distribution": dict(
            Counter(
                item["category"]
                for item in dataset
            )
        ),

        "evaluation_configuration": {

            "retrieval_limit": 50,

            "offset": 0,

            "warmup_queries": 1,

            "runs_per_query": 1,

            "latency_percentile_method": (
                "nearest_rank"
            ),

            "evaluation_scope": (
                "structured_sql_retrieval"
            )
        },

        "acceptance_passed": acceptance_passed,

        "summary": summary,

        "category_metrics": evaluate_categories(
            records
        ),

        "query_results": records
    }

    save_json_report(report)

    save_csv_report(records)

    print("\n" + "=" * 70)

    print("EVALUATION SUMMARY")

    print("=" * 70)

    print(
        json.dumps(
            summary,
            indent=4
        )
    )

    print(
        "\nAcceptance passed:",
        acceptance_passed
    )

    print("\nReports saved:")

    print(REPORT_FILE)

    print(SUMMARY_FILE)

    if not acceptance_passed:

        raise SystemExit(1)


if __name__ == "__main__":

    main()
