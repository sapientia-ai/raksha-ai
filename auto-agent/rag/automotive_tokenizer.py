
"""
Domain-specific tokenizer for automotive BM25 retrieval.
"""

import re
import unicodedata


AIS_PATTERN = re.compile(
    r"\bais[\s-]*(\d{1,4})(?!\d)",
    flags=re.IGNORECASE
)

TOKEN_PATTERN = re.compile(
    r"[a-z0-9]+(?:[-./][a-z0-9]+)*"
    r"|[≥≤±°%<>]"
)


def automotive_tokenize(text: str) -> list[str]:

    if not text:
        return []

    text = unicodedata.normalize("NFKC", text)

    text = text.lower()

    # Normalize Unicode dash variants
    for dash in ["–", "—", "−", "‐", "‑"]:
        text = text.replace(dash, "-")

    # Normalize AIS identifiers
    text = AIS_PATTERN.sub(
        lambda match: (
            f"ais-{int(match.group(1)):03d}"
        ),
        text
    )

    # Extract technical tokens
    tokens = TOKEN_PATTERN.findall(text)

    return tokens


if __name__ == "__main__":

    samples = [

        "AIS-007 (Rev. 5) technical specifications",

        "AIS 150 secondary braking requirements",

        "C-2.2.4: Initial speed 60 km/h",

        "AEBS and LDWS performance requirements",

        "Vehicle category M1 with GVW ≤ 3500 kg",

        "Temperature: 25 ± 2 °C",

        "GSR 911 (E) emission requirements",

        "MoRTH/CMVR/TAP-115/116"
    ]

    for sample in samples:

        print("\nOriginal:", sample)

        print(
            "Tokens:",
            automotive_tokenize(sample)
        )
