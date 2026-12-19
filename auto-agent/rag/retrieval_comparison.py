
"""
Compare baseline semantic retrieval against
metadata-constrained semantic retrieval.
"""

import json

from pathlib import Path

from retriever import AutomotiveRetriever

from metadata_utils import normalize_ais_code


PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "metadata_retrieval_comparison.json"
)

TOP_K = 5


TEST_CASES = [

    {
        "query": "AIS-007 technical specifications",
        "expected_codes": ["AIS-007"]
    },

    {
        "query": "AIS-150 emergency braking requirements",
        "expected_codes": ["AIS-150"]
    },

    {
        "query": "AIS-143 secondary braking system",
        "expected_codes": ["AIS-143"]
    },

    {
        "query": "AIS-002 indirect vision requirements",
        "expected_codes": ["AIS-002"]
    }
]


def evaluate_source_matching(
    response,
    expected_codes
):

    matches = []

    for result in response["results"]:

        metadata = result["metadata"]

        base_code = normalize_ais_code(
            metadata.get("ais_code", "")
        )

        matches.append(
            base_code in expected_codes
        )

    relevant_count = sum(matches)

    precision_at_k = (
        relevant_count / response["top_k"]
    )

    first_relevant_rank = next(

        (
            rank
            for rank, matched in enumerate(
                matches, start=1
            )
            if matched
        ),

        None
    )

    reciprocal_rank = (

        1 / first_relevant_rank

        if first_relevant_rank

        else 0.0
    )

    return {

        "source_matches": relevant_count,

        "source_precision_at_k":
            round(precision_at_k, 4),

        "first_relevant_rank":
            first_relevant_rank,

        "reciprocal_rank":
            round(reciprocal_rank, 4),

        "hit_rate":
            int(relevant_count > 0),

        "latency_ms":
            response["latency_ms"]
    }


def print_comparison(method, response, metrics):

    print("\nMETHOD:", method)

    print(
        "Source precision@5:",
        metrics["source_precision_at_k"]
    )

    print(
        "Reciprocal rank:",
        metrics["reciprocal_rank"]
    )

    print(
        "Latency:",
        metrics["latency_ms"],
        "ms"
    )

    for rank, result in enumerate(
        response["results"], start=1
    ):

        metadata = result["metadata"]

        print(
            f"Rank {rank} | "
            f"{metadata.get('ais_code')} | "
            f"{result['similarity_score']:.4f}"
        )


def main():

    retriever = AutomotiveRetriever()

    # Warm up model and database
    retriever.retrieve(
        "Vehicle safety requirements",
        top_k=1,
        use_metadata=False
    )

    comparisons = []

    for test in TEST_CASES:

        query = test["query"]

        expected_codes = test["expected_codes"]

        print("\n" + "=" * 80)

        print("QUERY:", query)

        # Baseline semantic search
        baseline = retriever.retrieve(
            query,
            top_k=TOP_K,
            use_metadata=False
        )

        # Metadata-constrained semantic search
        filtered = retriever.retrieve(
            query,
            top_k=TOP_K,
            use_metadata=True
        )

        baseline_metrics = evaluate_source_matching(
            baseline,
            expected_codes
        )

        filtered_metrics = evaluate_source_matching(
            filtered,
            expected_codes
        )

        print_comparison(
            "Baseline semantic",
            baseline,
            baseline_metrics
        )

        print_comparison(
            "Metadata-constrained semantic",
            filtered,
            filtered_metrics
        )

        comparisons.append({

            "query": query,

            "expected_codes": expected_codes,

            "baseline": {
                "metrics": baseline_metrics,
                "response": baseline
            },

            "metadata_constrained": {
                "metrics": filtered_metrics,
                "response": filtered
            }
        })

    print("\n" + "=" * 80)

    print("AGGREGATE COMPARISON")

    print("=" * 80)

    for method in [
        "baseline",
        "metadata_constrained"
    ]:

        metrics = [
            item[method]["metrics"]
            for item in comparisons
        ]

        print("\nMETHOD:", method)

        for key in [

            "source_precision_at_k",

            "reciprocal_rank",

            "hit_rate",

            "latency_ms"
        ]:

            average = sum(
                metric[key]
                for metric in metrics
            ) / len(metrics)

            print(
                f"Average {key}: {average:.4f}"
            )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "w", encoding="utf-8"
    ) as file:

        json.dump(
            comparisons,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nResults saved to:", OUTPUT_FILE)


if __name__ == "__main__":

    main()
