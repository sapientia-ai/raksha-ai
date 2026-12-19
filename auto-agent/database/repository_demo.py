
"""
Live demonstration of structured
automotive investigation retrieval.
"""

import json

from database.issue_repository import (
    AutomotiveIssueRepository
)


TEST_QUERIES = [

    {
        "name": "All investigations",
        "filters": {
            "limit": 5
        }
    },

    {
        "name": "ADAS investigations",
        "filters": {
            "system": "ADAS",
            "limit": 5
        }
    },

    {
        "name": "Critical braking issues",
        "filters": {
            "system": "Braking",
            "severity": "critical"
        }
    },

    {
        "name": "Unresolved AEBS cases",
        "filters": {
            "component": "AEBS",
            "unresolved_only": True
        }
    },

    {
        "name": "AIS-150 investigations",
        "filters": {
            "standard_id": "AIS-150"
        }
    },

    {
        "name": "Emergency braking keyword",
        "filters": {
            "keyword": "emergency braking"
        }
    },

    {
        "name": "Prototype B investigations",
        "filters": {
            "model": "Prototype B"
        }
    },

    {
        "name": "Exact investigation lookup",
        "filters": {
            "case_id": "INV-001"
        }
    },

    {
        "name": "Unknown keyword",
        "filters": {
            "keyword": "chocolate cake"
        }
    },

    {
        "name": "SQL injection resistance",
        "filters": {
            "keyword": "' OR 1=1 --"
        }
    }
]


def main():

    repository = AutomotiveIssueRepository()

    print(
        "Total database cases:",
        repository.count_cases()
    )

    for test in TEST_QUERIES:

        print("\n" + "=" * 65)

        print(test["name"])

        print("=" * 65)

        response = repository.search(
            test["filters"]
        )

        print(
            "Filters:",
            json.dumps(test["filters"])
        )

        print(
            "Status:",
            response["status"]
        )

        print(
            "Total matches:",
            response["total_matches"]
        )

        print(
            "Returned:",
            response["result_count"]
        )

        print(
            "Has more:",
            response["has_more"]
        )

        print(
            "Latency:",
            response["latency_ms"],
            "ms"
        )

        for case in response["results"]:

            print(
                case["case_id"],
                "|",
                case["severity"],
                "|",
                case["status"],
                "|",
                case["issue_title"]
            )

    print("\n" + "=" * 65)

    print("COMPLETE INVESTIGATION RECORD")

    print("=" * 65)

    print(
        json.dumps(
            repository.get_case("INV-001"),
            indent=4
        )
    )


if __name__ == "__main__":

    main()
