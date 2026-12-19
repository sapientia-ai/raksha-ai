
"""
Live evaluation of NHTSA normalization
and deterministic complaint filtering.

Only aggregate statistics and complaint IDs
are saved. Consumer narratives are not saved.
"""

import json

from time import perf_counter

from integrations.nhtsa_client import (
    NHTSAClient
)

from integrations.nhtsa_normalizer import (
    NHTSANormalizer
)

from integrations.nhtsa_filter import (
    NHTSAComplaintFilter
)

from integrations.nhtsa_schemas import (
    NHTSAComplaintSearchInput
)

from integrations.nhtsa_config import (
    EVALUATION_DIR
)


OUTPUT_FILE = (

    EVALUATION_DIR

    / "nhtsa_processing_report.json"
)


BASE_REQUEST = {

    "make": "Nissan",

    "model": "Rogue",

    "model_year": 2019
}


TEST_QUERIES = [

    ("N001", "All complaints", {}),

    ("N002", "AEBS complaints", {

        "component": "AEBS"
    }),

    ("N003", "Braking complaints", {

        "component": "Braking"
    }),

    ("N004", "ADAS complaints", {

        "component": "ADAS"
    }),

    ("N005", "Steering complaints", {

        "component": "Steering"
    }),

    ("N006", "ABS complaints", {

        "component": "ABS"
    }),

    ("N007", "Unexpected braking", {

        "component": "AEBS",

        "keyword": "unexpected braking"
    }),

    ("N008", "Reported crashes", {

        "crash_only": True
    }),

    ("N009", "Reported fires", {

        "fire_only": True
    }),

    ("N010", "Irrelevant keyword", {

        "keyword": "chocolate cake"
    })
]


def main():

    print("=" * 70)

    print("NHTSA COMPLAINT PROCESSING EVALUATION")

    print("=" * 70)

    with NHTSAClient() as client:

        fetched = client.fetch_complaints(
            BASE_REQUEST
        )

    normalizer = NHTSANormalizer()

    start = perf_counter()

    normalized = normalizer.normalize_batch(
        fetched
    )

    normalization_ms = (

        perf_counter() - start

    ) * 1000

    records = normalized["records"]

    normalization_statistics = {

        key: value

        for key, value in normalized.items()

        if key != "records"
    }

    print("\nNORMALIZATION STATISTICS")

    print(

        json.dumps(

            normalization_statistics,

            indent=4
        )
    )

    print(

        "\nNormalization latency:",

        round(normalization_ms, 3),

        "ms"
    )

    complaint_filter = NHTSAComplaintFilter()

    query_results = []

    print("\nFILTERING RESULTS")

    for query_id, description, filters in TEST_QUERIES:

        request = (

            NHTSAComplaintSearchInput.model_validate({

                **BASE_REQUEST,

                **filters,

                "limit": 5
            })
        )

        start = perf_counter()

        result = complaint_filter.filter_records(

            records,

            request
        )

        latency_ms = (

            perf_counter() - start

        ) * 1000

        query_result = {

            "query_id": query_id,

            "description": description,

            "filters": filters,

            "total_matches": result["total_matches"],

            "result_count": result["result_count"],

            "vehicle_mismatch_count": (
                result["vehicle_mismatch_count"]
            ),

            "has_more": result["has_more"],

            "latency_ms": round(
                latency_ms,
                3
            ),

            "ranking_details": (
                result["ranking_details"]
            )
        }

        query_results.append(
            query_result
        )

        print(

            f'{query_id} | '

            f'{description} | '

            f'Matches: {result["total_matches"]} | '

            f'Returned: {result["result_count"]} | '

            f'Latency: {latency_ms:.3f} ms'
        )

    all_query = query_results[0]

    negative_query = query_results[-1]

    record_accounting_valid = (

        fetched.api_record_count

        == (

            normalized["normalized_record_count"]

            + normalized["normalization_failure_count"]

            + fetched.invalid_record_count

            + fetched.duplicate_record_count
        )
    )

    report = {

        "fetch_metadata": fetched.metadata(),

        "normalization_statistics": (
            normalization_statistics
        ),

        "normalization_latency_ms": round(

            normalization_ms,

            3
        ),

        "query_results": query_results,

        "record_accounting_valid": (
            record_accounting_valid
        ),

        "negative_query_passed": (

            negative_query["total_matches"] == 0
        ),

        "vehicle_identity_exclusions": (

            all_query["vehicle_mismatch_count"]
        ),

        "average_filter_latency_ms": round(

            sum(

                item["latency_ms"]

                for item in query_results

            ) / len(query_results),

            3
        ),

        "acceptance_passed": (

            record_accounting_valid

            and len(records) > 0

            and all_query["total_matches"] > 0

            and normalized[
                "normalization_failure_count"
            ] == 0

            and negative_query["total_matches"] == 0
        ),

        "evaluation_scope": (

            "Processing smoke test, not annotated "
            "retrieval relevance evaluation."
        )
    }

    OUTPUT_FILE.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    temporary_file = OUTPUT_FILE.with_suffix(
        ".json.tmp"
    )

    try:

        temporary_file.write_text(

            json.dumps(
                report,
                indent=4
            ),

            encoding="utf-8"
        )

        temporary_file.replace(
            OUTPUT_FILE
        )

    finally:

        temporary_file.unlink(
            missing_ok=True
        )

    print("\nSUMMARY")

    print(

        json.dumps({

            "api_records": fetched.api_record_count,

            "normalized_records": len(records),

            "normalization_latency_ms": round(
                normalization_ms,
                3
            ),

            "average_filter_latency_ms": (
                report["average_filter_latency_ms"]
            ),

            "record_accounting_valid": (
                record_accounting_valid
            ),

            "negative_query_passed": (
                report["negative_query_passed"]
            ),

            "acceptance_passed": (
                report["acceptance_passed"]
            )

        }, indent=4)
    )

    print("\nReport saved:", OUTPUT_FILE)

    if not report["acceptance_passed"]:

        raise SystemExit(1)


if __name__ == "__main__":

    main()
