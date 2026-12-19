
"""
Detect explicit engineering clause identifiers
and prioritize matching clause headings.
"""

import re


PREFIXED_CLAUSE_PATTERN = re.compile(

    r"\b[A-Z]-\d+(?:\.\d+)+\b",

    flags=re.IGNORECASE
)


EXPLICIT_CLAUSE_PATTERN = re.compile(

    r"\b(?:clause|section|paragraph|para\.?)"
    r"\s+([A-Z]-\d+(?:\.\d+)+"
    r"|\d+(?:\.\d+)+)",

    flags=re.IGNORECASE
)


def extract_clause_ids(query):

    clauses = []

    clauses.extend(

        PREFIXED_CLAUSE_PATTERN.findall(query)
    )

    clauses.extend(

        EXPLICIT_CLAUSE_PATTERN.findall(query)
    )

    return list(dict.fromkeys(

        clause.upper()

        for clause in clauses
    ))


def contains_clause_heading(text, clause):

    pattern = (

        r"(?im)^\s*"

        + re.escape(clause)

        + r"(?![\w.-])"

        + r"(?=\s|:|$)"
    )

    return bool(re.search(pattern, text))


def prioritize_clauses(query, candidates):

    clauses = extract_clause_ids(query)

    ranked = []

    for candidate in candidates:

        item = dict(candidate)

        matches = [

            clause

            for clause in clauses

            if contains_clause_heading(

                item["page_content"],

                clause
            )
        ]

        item["matched_clauses"] = matches

        item["exact_clause_match"] = bool(matches)

        ranked.append(item)

    if clauses:

        ranked.sort(

            key=lambda item: (

                not item["exact_clause_match"],

                -item["reranker_score"],

                -item.get("rrf_score", 0)
            )
        )

    for rank, item in enumerate(
        ranked, start=1
    ):

        item["final_rank"] = rank

    return ranked


if __name__ == "__main__":

    queries = [

        "AIS-150 C-2.2.4 secondary braking",

        "Explain clause 5.2.1",

        "What is the braking distance at 60 km/h?",

        "Vehicle emergency braking requirements"
    ]

    for query in queries:

        print(query, "->", extract_clause_ids(query))

    print(

        contains_clause_heading(

            "C-2.2.4 The performance of "
            "the secondary braking system",

            "C-2.2.4"
        )
    )
