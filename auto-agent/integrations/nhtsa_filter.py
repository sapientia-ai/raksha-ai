
"""
Deterministic complaint filtering and ranking.
"""

from datetime import date

from integrations.nhtsa_schemas import (
    NormalizedComplaint,
    NHTSAComplaintSearchInput
)

from integrations.automotive_component_mapper import (
    resolve_component,
    contains_phrase,
    normalize_search_text
)


FILTER_VERSION = "1.0.0"


def matches_vehicle(complaint, request):

    for vehicle in complaint.vehicles:

        if (

            normalize_search_text(vehicle.make)

            == normalize_search_text(request.make)

            and normalize_search_text(vehicle.model)

            == normalize_search_text(request.model)

            and vehicle.model_year

            == request.model_year
        ):

            return True

    return False


def evaluate_complaint(

    complaint: NormalizedComplaint,

    request: NHTSAComplaintSearchInput

) -> dict:

    score = 0

    reasons = []

    if not matches_vehicle(
        complaint,
        request
    ):

        return {

            "matched": False,

            "score": 0,

            "reasons": [
                "vehicle_identity_not_verified"
            ]
        }

    if (

        request.crash_only

        and complaint.crash_reported is not True
    ):

        return {
            "matched": False,
            "score": 0,
            "reasons": ["crash_filter"]
        }

    if (

        request.fire_only

        and complaint.fire_reported is not True
    ):

        return {
            "matched": False,
            "score": 0,
            "reasons": ["fire_filter"]
        }

    if request.component:

        mapping = resolve_component(
            request.component
        )

        component_match = any(

            contains_phrase(

                complaint.components_raw,

                term
            )

            for term in mapping["component_terms"]
        )

        symptom_match = any(

            contains_phrase(

                complaint.summary,

                term
            )

            for term in mapping["symptom_terms"]
        )

        if not component_match and not symptom_match:

            return {

                "matched": False,

                "score": 0,

                "reasons": [
                    "component_filter"
                ]
            }

        if component_match:

            score += 4

            reasons.append(
                "component_classification_match"
            )

        if symptom_match:

            score += 2

            reasons.append(
                "domain_symptom_match"
            )

    if request.keyword:

        keyword_match = (

            contains_phrase(

                complaint.summary,

                request.keyword
            )

            or contains_phrase(

                complaint.components_raw,

                request.keyword
            )
        )

        if not keyword_match:

            return {

                "matched": False,

                "score": 0,

                "reasons": [
                    "keyword_filter"
                ]
            }

        score += 3

        reasons.append(
            "explicit_keyword_match"
        )

    return {

        "matched": True,

        "score": score,

        "reasons": reasons
    }


class NHTSAComplaintFilter:

    def filter_records(

        self,

        records: list[NormalizedComplaint],

        request: NHTSAComplaintSearchInput

    ) -> dict:

        matches = []

        vehicle_mismatch_count = 0

        for complaint in records:

            evaluation = evaluate_complaint(

                complaint,

                request
            )

            if not evaluation["matched"]:

                if (

                    "vehicle_identity_not_verified"

                    in evaluation["reasons"]
                ):

                    vehicle_mismatch_count += 1

                continue

            matches.append({

                "complaint": complaint,

                "relevance_score": (
                    evaluation["score"]
                ),

                "match_reasons": (
                    evaluation["reasons"]
                )
            })

        matches.sort(

            key=lambda item: (

                -item["relevance_score"],

                -(

                    item["complaint"].complaint_filed_date

                    or date.min

                ).toordinal(),

                item["complaint"].odi_number
            )
        )

        total_matches = len(matches)

        start = request.offset

        end = start + request.limit

        selected = matches[start:end]

        return {

            "filter_version": FILTER_VERSION,

            "total_matches": total_matches,

            "vehicle_mismatch_count": (
                vehicle_mismatch_count
            ),

            "result_count": len(selected),

            "has_more": (
                start + len(selected)
                < total_matches
            ),

            "records": [

                item["complaint"]

                for item in selected
            ],

            "ranking_details": [

                {

                    "complaint_id": (
                        item["complaint"].complaint_id
                    ),

                    "relevance_score": (
                        item["relevance_score"]
                    ),

                    "match_reasons": (
                        item["match_reasons"]
                    )
                }

                for item in selected
            ]
        }
