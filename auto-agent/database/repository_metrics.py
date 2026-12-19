
"""
Evaluation metrics for deterministic
automotive investigation retrieval.
"""

from math import ceil
from statistics import mean


METRICS_VERSION = "1.0.0"


def calculate_retrieval_metrics(
    expected_ids: list[str],
    retrieved_ids: list[str]
) -> dict:

    expected = set(expected_ids)

    retrieved = set(retrieved_ids)

    true_positives = len(
        expected & retrieved
    )

    false_positives = len(
        retrieved - expected
    )

    false_negatives = len(
        expected - retrieved
    )

    precision = (
        true_positives / len(retrieved)
        if retrieved
        else None
    )

    recall = (
        true_positives / len(expected)
        if expected
        else None
    )

    # F1 is defined for positive
    # ground-truth queries.

    if expected:

        p = precision or 0.0
        r = recall or 0.0

        f1 = (
            2 * p * r / (p + r)
            if p + r > 0
            else 0.0
        )

    else:

        f1 = None

    return {

        "true_positives": true_positives,

        "false_positives": false_positives,

        "false_negatives": false_negatives,

        "precision": precision,

        "recall": recall,

        "f1_score": f1,

        "exact_match": expected == retrieved,

        "duplicate_count": (
            len(retrieved_ids)
            - len(retrieved)
        ),

        "missing_ids": sorted(
            expected - retrieved
        ),

        "unexpected_ids": sorted(
            retrieved - expected
        ),

        "expected_no_results": not expected,

        "no_result_correct": (
            not retrieved
            if not expected
            else None
        )
    }


def percentile(
    values: list[float],
    percentile_value: float
) -> float | None:

    if not 0 <= percentile_value <= 100:

        raise ValueError(
            "Percentile must be between 0 and 100."
        )

    if not values:

        return None

    ordered = sorted(values)

    index = max(
        0,
        ceil(
            percentile_value / 100
            * len(ordered)
        ) - 1
    )

    return ordered[index]


def safe_mean(values):

    valid_values = [
        value
        for value in values
        if value is not None
    ]

    return (
        round(mean(valid_values), 6)
        if valid_values
        else None
    )


def aggregate_metrics(
    records: list[dict]
) -> dict:

    successful = [
        record
        for record in records
        if record["execution_status"] == "success"
    ]

    positive_queries = [
        record
        for record in successful
        if record["expected_ids"]
    ]

    negative_queries = [
        record
        for record in records
        if not record["expected_ids"]
    ]

    latencies = [
        record["latency_ms"]
        for record in successful
    ]

    total = len(records)

    exact_matches = sum(
        record["exact_match"]
        for record in successful
    )

    correct_counts = sum(
        record["count_correct"]
        for record in successful
    )

    correct_negative_queries = sum(
        record["execution_status"] == "success"
        and record["no_result_correct"] is True
        for record in negative_queries
    )

    tp = sum(
        record["true_positives"]
        for record in successful
    )

    fp = sum(
        record["false_positives"]
        for record in successful
    )

    fn = sum(
        record["false_negatives"]
        for record in successful
    )

    micro_precision = (
        tp / (tp + fp)
        if tp + fp
        else None
    )

    micro_recall = (
        tp / (tp + fn)
        if tp + fn
        else None
    )

    return {

        "total_queries": total,

        "successful_queries": len(successful),

        "failed_queries": (
            total - len(successful)
        ),

        "execution_success_rate": (
            len(successful) / total
            if total else None
        ),

        "positive_queries_evaluated": len(
            positive_queries
        ),

        "negative_queries": len(
            negative_queries
        ),

        "macro_precision": safe_mean([
            record["precision"] or 0.0
            for record in positive_queries
        ]),

        "macro_recall": safe_mean([
            record["recall"]
            for record in positive_queries
        ]),

        "macro_f1": safe_mean([
            record["f1_score"]
            for record in positive_queries
        ]),

        "micro_precision": micro_precision,

        "micro_recall": micro_recall,

        "exact_match_accuracy": (
            exact_matches / total
            if total else None
        ),

        "count_accuracy": (
            correct_counts / total
            if total else None
        ),

        "no_result_accuracy": (
            correct_negative_queries
            / len(negative_queries)
            if negative_queries else None
        ),

        "total_duplicate_results": sum(
            record["duplicate_count"]
            for record in successful
        ),

        "average_latency_ms": safe_mean(
            latencies
        ),

        "p95_latency_ms": percentile(
            latencies, 95
        ),

        "minimum_latency_ms": (
            min(latencies)
            if latencies else None
        ),

        "maximum_latency_ms": (
            max(latencies)
            if latencies else None
        )
    }
