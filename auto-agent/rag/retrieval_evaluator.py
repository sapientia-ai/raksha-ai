
"""
Comparative evaluation of automotive RAG.

R1: Semantic
R2: Semantic + metadata
R3: BM25
R4: Hybrid RRF + metadata
R5: Hybrid + cross-encoder
R6: Hybrid + cross-encoder + clause priority
"""

import csv
import json
import time
import logging

from pathlib import Path
from collections import defaultdict

import numpy as np

from advanced_retriever import (
    AutomotiveAdvancedRetriever
)

from evaluation_metrics import evaluate_response


PROJECT_ROOT = Path(__file__).resolve().parents[1]

EVALUATION_DIR = (

    PROJECT_ROOT / "data" / "evaluation"
)

DATASET_FILE = (

    EVALUATION_DIR / "retrieval_test_dataset.json"
)

REPORT_FILE = (

    EVALUATION_DIR / "retrieval_evaluation_report.json"
)

SUMMARY_FILE = (

    EVALUATION_DIR / "retrieval_evaluation_summary.csv"
)

ANNOTATION_FILE = (

    EVALUATION_DIR / "passage_annotation_pool.csv"
)

TOP_K = 5

CANDIDATE_K = 30

TEST_MODE = True

TEST_IDS = {

    "Q001",

    "Q006",

    "Q011",

    "Q023",

    "Q024"
}

METHODS = [

    "R1_semantic",

    "R2_metadata_semantic",

    "R3_bm25",

    "R4_hybrid_rrf",

    "R5_cross_encoder",

    "R6_clause_priority"
]

logging.basicConfig(

    level=logging.INFO,

    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


class RetrievalEvaluator:

    def __init__(self):

        self.advanced = AutomotiveAdvancedRetriever()

        self.hybrid = self.advanced.hybrid

        self.semantic = self.hybrid.semantic_retriever

        self.bm25 = self.hybrid.bm25_retriever


    def warmup(self):

        logger.info("Warming up retrieval models")

        self.advanced.retrieve(

            "Vehicle braking requirements",

            top_k=TOP_K,

            candidate_k=CANDIDATE_K
        )


    def run_method(self, method, query):

        if method == "R1_semantic":

            return self.semantic.retrieve(

                query=query,

                top_k=TOP_K,

                use_metadata=False
            )

        if method == "R2_metadata_semantic":

            return self.semantic.retrieve(

                query=query,

                top_k=TOP_K,

                use_metadata=True
            )

        if method == "R3_bm25":

            return self.bm25.retrieve(

                query=query,

                top_k=TOP_K,

                use_metadata=False
            )

        if method == "R4_hybrid_rrf":

            return self.hybrid.retrieve(

                query=query,

                top_k=TOP_K,

                candidate_k=CANDIDATE_K,

                use_metadata=True
            )

        if method == "R5_cross_encoder":

            return self.advanced.retrieve(

                query=query,

                top_k=TOP_K,

                candidate_k=CANDIDATE_K,

                use_metadata=True,

                use_clause_priority=False
            )

        if method == "R6_clause_priority":

            return self.advanced.retrieve(

                query=query,

                top_k=TOP_K,

                candidate_k=CANDIDATE_K,

                use_metadata=True,

                use_clause_priority=True
            )

        raise ValueError(

            f"Unknown method: {method}"
        )


    def evaluate(self, test_cases):

        records = []

        annotation_pool = {}

        for index, test_case in enumerate(

            test_cases, start=1
        ):

            query = test_case["query"]

            print("\n" + "=" * 80)

            print(

                f"TEST {index}/{len(test_cases)}",

                test_case["id"]
            )

            print("QUERY:", query)

            for method in METHODS:

                try:

                    response = self.run_method(

                        method, query
                    )

                    metrics = evaluate_response(

                        test_case,

                        response,

                        k=TOP_K
                    )

                    record = {

                        "query_id": test_case["id"],

                        "category":
                            test_case["category"],

                        "query": query,

                        "method": method,

                        "status": "success",

                        "metrics": metrics,

                        "response": response
                    }

                    records.append(record)

                    print(

                        f"{method:25s} | "

                        f"Results: {len(response['results'])} | "

                        f"Latency: {response['latency_ms']:.2f} ms"
                    )

                    for result in response["results"]:

                        key = (

                            test_case["id"],

                            result["chunk_id"]
                        )

                        if key not in annotation_pool:

                            metadata = result["metadata"]

                            annotation_pool[key] = {

                                "query_id":
                                    test_case["id"],

                                "query": query,

                                "category":
                                    test_case["category"],

                                "chunk_id":
                                    result["chunk_id"],

                                "ais_code":
                                    metadata.get("ais_code", ""),

                                "title":
                                    metadata.get("title", ""),

                                "page_number":
                                    metadata.get("page_number", ""),

                                "source_url":
                                    metadata.get("source_url", ""),

                                "page_content":
                                    result["page_content"],

                                "relevance_grade":
                                    test_case.get(

                                        "relevance_labels", {}

                                    ).get(

                                        result["chunk_id"], ""
                                    )
                            }

                except Exception as error:

                    logger.exception(

                        "Evaluation failed: %s | %s",

                        test_case["id"], method
                    )

                    records.append({

                        "query_id": test_case["id"],

                        "category":
                            test_case["category"],

                        "query": query,

                        "method": method,

                        "status": "error",

                        "error": str(error)
                    })

        return records, list(annotation_pool.values())


def aggregate_metrics(records):

    summary = {}

    for method in METHODS:

        method_records = [

            record

            for record in records

            if record["method"] == method
        ]

        successful = [

            record

            for record in method_records

            if record["status"] == "success"
        ]

        metric_values = defaultdict(list)

        for record in successful:

            for key, value in record["metrics"].items():

                if isinstance(value, (int, float)):

                    metric_values[key].append(value)

        aggregate = {

            "total_queries": len(method_records),

            "successful_queries": len(successful),

            "failed_queries":

                len(method_records) - len(successful)
        }

        for key, values in metric_values.items():

            aggregate[f"avg_{key}"] = round(

                float(np.mean(values)), 4
            )

            aggregate[f"n_{key}"] = len(values)

        latencies = metric_values.get(

            "latency_ms", []
        )

        if latencies:

            aggregate["p95_latency_ms"] = round(

                float(np.percentile(latencies, 95)), 4
            )

        summary[method] = aggregate

    return summary


def save_csv(path, rows):

    if not rows:
        return

    fieldnames = list(dict.fromkeys(

        key

        for row in rows

        for key in row
    ))

    with path.open(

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


def main():

    EVALUATION_DIR.mkdir(

        parents=True,

        exist_ok=True
    )

    with DATASET_FILE.open(

        "r", encoding="utf-8"

    ) as file:

        test_cases = json.load(file)

    if TEST_MODE:

        test_cases = [

            item

            for item in test_cases

            if item["id"] in TEST_IDS
        ]

    if not test_cases:

        raise ValueError("No evaluation queries found")

    evaluator = RetrievalEvaluator()

    evaluator.warmup()

    start_time = time.perf_counter()

    records, annotation_pool = evaluator.evaluate(

        test_cases
    )

    summary = aggregate_metrics(records)

    report = {

        "test_mode": TEST_MODE,

        "query_count": len(test_cases),

        "method_count": len(METHODS),

        "top_k": TOP_K,

        "candidate_k": CANDIDATE_K,

        "total_execution_seconds": round(

            time.perf_counter() - start_time, 2
        ),

        "summary": summary,

        "records": records
    }

    # Keep smoke-test output separate from
    # full evaluation output.

    suffix = "_test" if TEST_MODE else ""

    report_path = REPORT_FILE.with_name(

        REPORT_FILE.stem + suffix + ".json"
    )

    summary_path = SUMMARY_FILE.with_name(

        SUMMARY_FILE.stem + suffix + ".csv"
    )

    annotation_path = ANNOTATION_FILE.with_name(

        ANNOTATION_FILE.stem + suffix + ".csv"
    )

    with report_path.open(

        "w", encoding="utf-8"

    ) as file:

        json.dump(

            report,

            file,

            indent=4,

            ensure_ascii=False
        )

    summary_rows = [

        {"method": method, **metrics}

        for method, metrics in summary.items()
    ]

    save_csv(summary_path, summary_rows)

    save_csv(annotation_path, annotation_pool)

    print("\n" + "=" * 80)

    print("AGGREGATE RETRIEVAL EVALUATION")

    print("=" * 80)

    for method, metrics in summary.items():

        print("\nMETHOD:", method)

        for key, value in metrics.items():

            print(f"{key}: {value}")

    print("\nANNOTATION POOL SIZE:", len(annotation_pool))

    print("\nReport:", report_path)

    print("Summary:", summary_path)

    print("Annotation pool:", annotation_path)


if __name__ == "__main__":

    main()
