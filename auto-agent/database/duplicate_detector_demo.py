
"""
Duplicate detection demonstration against the
existing project SQLite database.

Read-only database operations.
"""

import json
import time

from copy import deepcopy
from pathlib import Path
from datetime import datetime, timezone

from database.case_creation_schemas import (
    CaseCreationInput
)

from database.duplicate_detector import (
    AutomotiveDuplicateDetector
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

REPORT_PATH = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "duplicate_detection_report.json"
)


BASE_CASE = {
    "vehicle": {
        "make": "Synthetic Motors",
        "model": "Prototype A",
        "model_year": 2025,
        "vehicle_category": "M1"
    },

    "system": "ADAS",

    "component": "AEBS",

    "issue_title":
        "Unexpected emergency braking",

    "issue_description":
        "Emergency braking occurs without "
        "a visible obstacle in the vehicle path.",

    "operating_conditions":
        "Highway driving during heavy rain",

    "severity": "high"
}


def build_test_cases():

    exact = deepcopy(BASE_CASE)

    fuzzy = deepcopy(BASE_CASE)

    fuzzy["issue_title"] = (
        "Unexpected automatic emergency braking"
    )

    fuzzy["issue_description"] = (
        "Emergency braking occurs without any "
        "visible obstacle in the vehicle path."
    )

    new_issue = deepcopy(BASE_CASE)

    new_issue["issue_title"] = (
        "AEBS warning indicator unavailable"
    )

    new_issue["issue_description"] = (
        "Dashboard warning lamp remains off "
        "during diagnostic self test."
    )

    new_issue["operating_conditions"] = (
        "Stationary workshop inspection"
    )

    different_vehicle = deepcopy(BASE_CASE)

    different_vehicle["vehicle"]["model"] = (
        "Prototype Z"
    )

    return [
        {
            "test_id": "DD-01",
            "description": "Exact duplicate",
            "case": exact,
            "expected_duplicate": True,
            "expected_case_id": "INV-001"
        },
        {
            "test_id": "DD-02",
            "description": "Fuzzy duplicate",
            "case": fuzzy,
            "expected_duplicate": True,
            "expected_case_id": "INV-001"
        },
        {
            "test_id": "DD-03",
            "description": "Different symptom",
            "case": new_issue,
            "expected_duplicate": False,
            "expected_case_id": None
        },
        {
            "test_id": "DD-04",
            "description": "Different vehicle",
            "case": different_vehicle,
            "expected_duplicate": False,
            "expected_case_id": None
        }
    ]


def main():

    detector = AutomotiveDuplicateDetector(
        threshold=0.80
    )

    results = []

    print("=" * 60)
    print("AUTOMOTIVE DUPLICATE DETECTION")
    print("=" * 60)

    for test in build_test_cases():

        start = time.perf_counter()

        try:

            case = CaseCreationInput.model_validate(
                test["case"]
            )

            result = detector.detect(case)

            found_ids = {
                item["case_id"]
                for item in result["duplicate_cases"]
            }

            expected_id = test["expected_case_id"]

            passed = (
                result["duplicate_found"]
                == test["expected_duplicate"]

                and (
                    expected_id is None
                    or expected_id in found_ids
                )
            )

        except Exception as exc:

            passed = False

            result = {
                "error_type": type(exc).__name__,
                "error_message": str(exc)
            }

        record = {
            "test_id": test["test_id"],
            "description": test["description"],
            "expected_duplicate":
                test["expected_duplicate"],
            "passed": passed,
            "result": result,
            "latency_ms": round(
                (
                    time.perf_counter() - start
                ) * 1000,
                3
            )
        }

        results.append(record)

        print(
            f"\n[{test['test_id']}] "
            f"{test['description']}"
        )

        print(
            json.dumps(
                result,
                indent=2
            )
        )

        print(
            "Result:",
            "PASS" if passed else "FAIL"
        )

    total = len(results)

    passed_count = sum(
        item["passed"]
        for item in results
    )

    summary = {
        "total_tests": total,
        "passed_tests": passed_count,
        "failed_tests": total - passed_count,
        "pass_rate_percent":
            round(
                passed_count / total * 100,
                2
            ),

        "average_latency_ms":
            round(
                sum(
                    item["latency_ms"]
                    for item in results
                ) / total,
                3
            )
    }

    report = {
        "generated_at":
            datetime.now(
                timezone.utc
            ).isoformat(),

        "threshold": detector.threshold,

        "summary": summary,

        "test_results": results
    }

    REPORT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = REPORT_PATH.with_suffix(
        ".json.tmp"
    )

    temporary_path.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    temporary_path.replace(REPORT_PATH)

    print("\n" + "=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)

    print(json.dumps(summary, indent=2))

    print("\nReport saved:", REPORT_PATH)

    return passed_count == total


if __name__ == "__main__":

    passed = main()

    raise SystemExit(
        0 if passed else 1
    )
