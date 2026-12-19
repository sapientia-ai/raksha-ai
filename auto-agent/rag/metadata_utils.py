
"""
Utilities for normalizing automotive standard identifiers.
"""

import re


AIS_PATTERN = re.compile(
    r"\bAIS[\s-]*(\d{1,4})(?!\d)",
    flags=re.IGNORECASE
)


def normalize_ais_code(value: str):

    if not value:
        return None

    match = AIS_PATTERN.search(value)

    if not match:
        return None

    number = int(match.group(1))

    return f"AIS-{number:03d}"


def extract_ais_codes(query: str):

    matches = AIS_PATTERN.findall(query)

    codes = [
        f"AIS-{int(number):03d}"
        for number in matches
    ]

    # Remove duplicates while preserving order
    return list(dict.fromkeys(codes))


if __name__ == "__main__":

    samples = [
        "AIS-007(Rev. 5) - Table 15 A",
        "AIS 007 (Rev. 5)",
        "AIS-007/2004",
        "AIS-002 (Part 1)(Rev. 2):2023",
        "AIS-150 and Corrigendum 1"
    ]

    for sample in samples:

        print(
            sample,
            "->",
            normalize_ais_code(sample)
        )

    query = "Compare AIS-007 and AIS 150"

    print("\nQuery:", query)

    print(
        "Extracted codes:",
        extract_ais_codes(query)
    )
