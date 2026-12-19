
"""
Rule-based query analysis for automotive
knowledge retrieval.
"""

from metadata_utils import extract_ais_codes


def analyze_query(query: str):

    query = query.strip()

    if not query:
        raise ValueError("Query cannot be empty")

    ais_codes = extract_ais_codes(query)

    metadata_filter = None

    if len(ais_codes) == 1:

        metadata_filter = {
            "ais_base_code": ais_codes[0]
        }

        query_type = "single_standard"

    elif len(ais_codes) > 1:

        metadata_filter = {
            "ais_base_code": {
                "$in": ais_codes
            }
        }

        query_type = "multiple_standards"

    else:

        query_type = "general_technical"

    return {

        "original_query": query,

        "query_type": query_type,

        "ais_codes": ais_codes,

        "metadata_filter": metadata_filter
    }


if __name__ == "__main__":

    import json

    queries = [

        "AIS-007 technical specifications",

        "Compare AIS-007 and AIS-150",

        "What are the performance requirements "
        "for emergency braking systems?",

        "Requirements under AIS 143",

        "AIS-9999 technical requirements"
    ]

    for query in queries:

        print("\n" + "=" * 60)

        print(
            json.dumps(
                analyze_query(query),
                indent=4
            )
        )
