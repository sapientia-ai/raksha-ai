
"""
Controlled output projection for vehicle issue lookup.

This is a data-minimization boundary,
not a complete prompt-injection defense.
"""

from services.investigation_schemas import (
    UnifiedIssueSearchResponse
)


PROJECTION_VERSION = "1.0.0"


def project_local_record(record):

    projected = {

        "case_id": record["case_id"],

        "source": "local_database",

        "source_type": record["source_type"],

        "severity": record["severity"],

        "status": record["status"],

        "root_cause_status": record[
            "root_cause_status"
        ]
    }

    if record["source_type"] == "synthetic":

        projected.update({

            "vehicle": record["vehicle"],

            "system": record["system"],

            "issue_title": record["issue_title"],

            "issue_description": record[
                "issue_description"
            ],

            "operating_conditions": record[
                "operating_conditions"
            ],

            "root_cause": record["root_cause"],

            "corrective_action": record[
                "corrective_action"
            ],

            "standard_references": record[
                "standard_references"
            ],

            "verification_status": (
                "fictional_simulation"
            )
        })

    else:

        projected["verification_status"] = (
            "unverified_user_report"
        )

        projected["root_cause_status"] = "unknown"

        projected["content_withheld"] = True

    return projected


def project_public_record(record):

    return {

        "complaint_id": record["complaint_id"],

        "odi_number": record["odi_number"],

        "source": "NHTSA",

        "source_type": "public_complaint",

        "jurisdiction": "United States",

        "verification_status": (
            "unverified_consumer_report"
        ),

        "root_cause_status": "unknown",

        "incident_date": record["incident_date"],

        "complaint_filed_date": record[
            "complaint_filed_date"
        ],

        "crash_reported": record["crash_reported"],

        "fire_reported": record["fire_reported"],

        "injuries_reported": record[
            "injuries_reported"
        ],

        "deaths_reported": record[
            "deaths_reported"
        ],

        "source_url": (
            "https://www.nhtsa.gov/"
            "vehicle-safety/complaints"
        ),

        "retrieved_at": record["retrieved_at"],

        "narrative_withheld": True
    }


def project_source(source):

    results = []

    if source["local_data"] is not None:

        results = [

            project_local_record(record)

            for record in source[
                "local_data"
            ]["results"]
        ]

    if source["public_data"] is not None:

        results = [

            project_public_record(record)

            for record in source[
                "public_data"
            ]["results"]
        ]

    return {

        "source": source["source"],

        "status": source["status"],

        "total_matches": source["total_matches"],

        "result_count": len(results),

        "latency_ms": source["latency_ms"],

        "has_more": (

            source["local_data"]["has_more"]

            if source["local_data"] is not None

            else source["public_data"]["has_more"]

            if source["public_data"] is not None

            else False
        ),

        "results": results
    }


def project_tool_response(response):

    validated = (
        UnifiedIssueSearchResponse
        .model_validate(response)
        .model_dump(mode="json")
    )

    return {

        "projection_version": PROJECTION_VERSION,

        "status": validated["status"],

        "source_mode": validated["request"]["source"],

        "local": project_source(
            validated["local"]
        ),

        "public": project_source(
            validated["public"]
        ),

        "total_matches": validated["total_matches"],

        "total_results": validated["total_results"],

        "failed_source_count": validated[
            "failed_source_count"
        ],

        "total_latency_ms": validated[
            "total_latency_ms"
        ],

        "regulatory_compliance_verified": False,

        "limitations": [

            "Synthetic investigations are fictional.",

            "Public complaints are unverified reports.",

            "Public narratives are withheld.",

            "Public results are candidate matches "
            "for the requested filters.",

            "Similar symptoms do not establish "
            "a shared root cause.",

            "Counts are records, not unique incidents."
        ]
    }
