
"""
Live unified retrieval smoke test.

Uses the existing SQLite database and
public NHTSA API.

Only aggregate metrics and evidence IDs
are saved to the evaluation report.
"""

import json
import sqlite3

from datetime import datetime, timezone
from unittest.mock import MagicMock

from pydantic import ValidationError

from integrations.nhtsa_config import (
    EVALUATION_DIR
)

from services.investigation_service import (
    UnifiedInvestigationService
)


OUTPUT_FILE = (

    EVALUATION_DIR

    / "unified_retrieval_report.json"
)


PUBLIC_QUERY = {

    "make": "Nissan",

    "model": "Rogue",

    "model_year": 2019,

    "component": "AEBS",

    "limit": 5
}


COMBINED_QUERY = {

    "source": "both",

    "local_query": {

        "system": "ADAS",

        "component": "AEBS",

        "limit": 5
    },

    "public_query": PUBLIC_QUERY
}


TEST_QUERIES = [

    (

        "U001",

        "Exact local investigation",

        {

            "source": "local",

            "local_query": {

                "case_id": "INV-001"
            }
        }
    ),

    (

        "U002",

        "Local ADAS investigations",

        {

            "source": "local",

            "local_query": {

                "system": "ADAS",

                "limit": 5
            }
        }
    ),

    (

        "U003",

        "Nonexistent local investigation",

        {

            "source": "local",

            "local_query": {

                "case_id": "INV-999"
            }
        }
    ),

    (

        "U004",

        "Public AEBS complaints",

        {

            "source": "public",

            "public_query": PUBLIC_QUERY
        }
    ),

    (

        "U005",

        "Combined AEBS retrieval",

        COMBINED_QUERY
    )
]


def summarize_source(source):

    local_data = source.get("local_data")

    public_data = source.get("public_data")

    evidence_ids = []

    if local_data:

        evidence_ids = [

            item["case_id"]

            for item in local_data["results"]
        ]

    if public_data:

        evidence_ids = [

            item["complaint_id"]

            for item in public_data["results"]
        ]

    return {

        "status": source["status"],

        "total_matches": source["total_matches"],

        "result_count": source["result_count"],

        "latency_ms": source["latency_ms"],

        "error_code": source["error_code"],

        "evidence_ids": evidence_ids
    }


def summarize_response(

    query_id,

    description,

    response
):

    return {

        "query_id": query_id,

        "description": description,

        "status": response["status"],

        "local": summarize_source(
            response["local"]
        ),

        "public": summarize_source(
            response["public"]
        ),

        "total_matches": response["total_matches"],

        "total_results": response["total_results"],

        "total_latency_ms": (
            response["total_latency_ms"]
        ),

        "failed_source_count": (
            response["failed_source_count"]
        )
    }


def main():

    print("=" * 70)

    print("UNIFIED INVESTIGATION RETRIEVAL")

    print("=" * 70)

    results = []

    with UnifiedInvestigationService() as service:

        for query_id, description, request in TEST_QUERIES:

            response = service.search(request)

            summary = summarize_response(

                query_id,

                description,

                response
            )

            results.append(summary)

    # ======================================
    # SIMULATED PUBLIC FAILURE
    # ======================================

    unavailable_public = MagicMock()

    unavailable_public.search.side_effect = (
        RuntimeError("Simulated API failure")
    )

    with UnifiedInvestigationService(

        nhtsa_service=unavailable_public

    ) as service:

        response = service.search(
            COMBINED_QUERY
        )

        results.append(

            summarize_response(

                "U006",

                "Simulated public API failure",

                response
            )
        )

    # ======================================
    # SIMULATED LOCAL FAILURE
    # ======================================

    unavailable_repository = MagicMock()

    unavailable_repository.search.side_effect = (

        sqlite3.OperationalError(
            "Simulated database failure"
        )
    )

    with UnifiedInvestigationService(

        repository=unavailable_repository

    ) as service:

        response = service.search(
            COMBINED_QUERY
        )

        results.append(

            summarize_response(

                "U007",

                "Simulated database failure",

                response
            )
        )

    # ======================================
    # SYNTHETIC VEHICLE REJECTION
    # ======================================

    synthetic_vehicle_rejected = False

    with UnifiedInvestigationService() as service:

        try:

            service.search({

                "source": "public",

                "public_query": {

                    "make": "Synthetic Motors",

                    "model": "Prototype A",

                    "model_year": 2025
                }
            })

        except ValidationError:

            synthetic_vehicle_rejected = True

    # ======================================
    # ACCEPTANCE CHECKS
    # ======================================

    by_id = {

        item["query_id"]: item

        for item in results
    }

    checks = {

        "U001_exact_case": (

            by_id["U001"]["local"]["evidence_ids"]

            == ["INV-001"]
        ),

        "U002_adas_count": (

            by_id["U002"]["local"]["total_matches"]

            == 15
        ),

        "U003_no_results": (

            by_id["U003"]["status"]

            == "no_results"
        ),

        "U004_public_retrieval": (

            by_id["U004"]["public"]["status"]

            in ("success", "partial")

            and by_id["U004"]["public"]["result_count"] > 0
        ),

        "U005_combined_retrieval": (

            by_id["U005"]["local"]["result_count"] == 2

            and by_id["U005"]["public"]["result_count"] > 0

            and by_id["U005"]["failed_source_count"] == 0
        ),

        "U006_public_failure_recovery": (

            by_id["U006"]["status"] == "partial"

            and by_id["U006"]["local"]["result_count"] == 2

            and by_id["U006"]["public"]["status"] == "error"
        ),

        "U007_local_failure_recovery": (

            by_id["U007"]["status"] == "partial"

            and by_id["U007"]["local"]["status"] == "error"

            and by_id["U007"]["public"]["result_count"] > 0
        ),

        "U008_synthetic_vehicle_rejected": (

            synthetic_vehicle_rejected
        )
    }

    report = {

        "evaluation_version": "1.0.0",

        "evaluated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "query_results": results,

        "acceptance_checks": checks,

        "passed_checks": sum(checks.values()),

        "total_checks": len(checks),

        "acceptance_passed": all(
            checks.values()
        ),

        "evaluation_scope": (

            "Integration smoke test. Not a "
            "retrieval relevance benchmark."
        )
    }

    for item in results:

        print(

            f'{item["query_id"]} | '

            f'{item["description"]} | '

            f'{item["status"]} | '

            f'Local: {item["local"]["result_count"]} | '

            f'Public: {item["public"]["result_count"]} | '

            f'{item["total_latency_ms"]:.3f} ms'
        )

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

    print("\nACCEPTANCE CHECKS")

    print(
        json.dumps(checks, indent=4)
    )

    print(

        f'\nPassed: {report["passed_checks"]}'

        f'/{report["total_checks"]}'
    )

    print(

        "Acceptance passed:",

        report["acceptance_passed"]
    )

    print("\nReport saved:", OUTPUT_FILE)

    if not report["acceptance_passed"]:

        raise SystemExit(1)


if __name__ == "__main__":

    main()
