
"""
Evaluation metrics for automotive RAG retrieval.

Separates source matching, exact clause matching
and human-labelled passage relevance.
"""

import math

from metadata_utils import normalize_ais_code
from clause_utils import contains_clause_heading


def reciprocal_rank(matches):

    for rank, matched in enumerate(matches, start=1):

        if matched:
            return 1.0 / rank

    return 0.0


def dcg(grades):

    return sum(

        (2 ** grade - 1) / math.log2(rank + 1)

        for rank, grade in enumerate(
            grades, start=1
        )
    )


def evaluate_sources(
    results,
    expected_codes,
    k=5
):

    if not expected_codes:
        return {}

    expected = set(expected_codes)

    retrieved_codes = [

        normalize_ais_code(

            result["metadata"].get("ais_code", "")

        )

        for result in results[:k]
    ]

    matches = [

        code in expected

        for code in retrieved_codes
    ]

    matched_codes = (

        set(retrieved_codes) & expected
    )

    return {

        "source_precision_at_k":
            sum(matches) / k,

        "source_mrr":
            reciprocal_rank(matches),

        "source_hit_rate":
            int(any(matches)),

        "source_coverage_at_k":
            len(matched_codes) / len(expected)
    }


def evaluate_clauses(
    results,
    expected_clauses,
    expected_codes=None,
    k=5
):

    if not expected_clauses:
        return {}

    expected_codes = set(
        expected_codes or []
    )

    matches = []

    for result in results[:k]:

        code = normalize_ais_code(

            result["metadata"].get("ais_code", "")
        )

        correct_source = (

            not expected_codes

            or code in expected_codes
        )

        matched = (

            correct_source

            and any(

                contains_clause_heading(

                    result["page_content"],

                    clause
                )

                for clause in expected_clauses
            )
        )

        matches.append(matched)

    return {

        "exact_clause_at_1":

            int(bool(matches) and matches[0]),

        "exact_clause_at_k":

            int(any(matches)),

        "exact_clause_mrr":

            reciprocal_rank(matches)
    }


def evaluate_passages(
    results,
    relevance_labels,
    k=5
):

    if not relevance_labels:
        return {}

    retrieved = results[:k]

    retrieved_ids = [

        item["chunk_id"]

        for item in retrieved
    ]

    # Missing annotations are unknown,
    # not automatically irrelevant.

    unjudged = [

        chunk_id

        for chunk_id in retrieved_ids

        if chunk_id not in relevance_labels
    ]

    coverage = (

        (len(retrieved_ids) - len(unjudged))

        / len(retrieved_ids)

        if retrieved_ids else 1.0
    )

    if unjudged:

        return {

            "judgement_coverage": coverage,

            "unjudged_count": len(unjudged)
        }

    grades = [

        relevance_labels[chunk_id]

        for chunk_id in retrieved_ids
    ]

    matches = [

        grade >= 2

        for grade in grades
    ]

    known_relevant = {

        chunk_id

        for chunk_id, grade

        in relevance_labels.items()

        if grade >= 2
    }

    retrieved_relevant = (

        set(retrieved_ids) & known_relevant
    )

    ideal_grades = sorted(

        relevance_labels.values(),

        reverse=True

    )[:k]

    ideal_dcg = dcg(ideal_grades)

    metrics = {

        "judgement_coverage": coverage,

        "passage_precision_at_k":

            sum(matches) / k,

        "passage_mrr":

            reciprocal_rank(matches),

        "passage_hit_rate":

            int(any(matches))
    }

    if known_relevant:

        metrics["pooled_recall_at_k"] = (

            len(retrieved_relevant)

            / len(known_relevant)
        )

    if ideal_dcg > 0:

        metrics["pooled_ndcg_at_k"] = (

            dcg(grades) / ideal_dcg
        )

    return metrics


def evaluate_response(
    test_case,
    response,
    k=5
):

    results = response["results"]

    metrics = {

        "latency_ms": response["latency_ms"],

        "result_count": len(results)
    }

    metrics.update(

        evaluate_sources(

            results,

            test_case.get("expected_codes", []),

            k
        )
    )

    metrics.update(

        evaluate_clauses(

            results,

            test_case.get("expected_clauses", []),

            test_case.get("expected_codes", []),

            k
        )
    )

    metrics.update(

        evaluate_passages(

            results,

            test_case.get("relevance_labels", {}),

            k
        )
    )

    if test_case.get("expected_no_results"):

        metrics["no_result_accuracy"] = (

            int(len(results) == 0)
        )

    return metrics
