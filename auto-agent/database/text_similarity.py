
"""
Deterministic text similarity utilities.

Version: 1.0.0
"""

import re
import unicodedata

from difflib import SequenceMatcher


SIMILARITY_VERSION = "1.0.0"

SEQUENCE_WEIGHT = 0.60
JACCARD_WEIGHT = 0.40


# ==================================================
# 1. Text normalization
# ==================================================

def normalize_text(value: str | None) -> str:

    if not value:
        return ""

    text = unicodedata.normalize(
        "NFKC",
        value
    ).casefold()

    # Remove the prefix used in our synthetic dataset.
    text = re.sub(
        r"^synthetic investigation\s*:\s*",
        "",
        text
    )

    # Replace punctuation with spaces.
    text = re.sub(
        r"[^\w\s]",
        " ",
        text
    )

    # Normalize whitespace.
    text = re.sub(
        r"\s+",
        " ",
        text
    ).strip()

    return text


# ==================================================
# 2. Sequence similarity
# ==================================================

def sequence_similarity(
    first: str,
    second: str
) -> float:

    first = normalize_text(first)
    second = normalize_text(second)

    if not first or not second:
        return 0.0

    # SequenceMatcher can depend on argument order.
    # Average both directions for symmetry.

    forward = SequenceMatcher(
        None,
        first,
        second,
        autojunk=False
    ).ratio()

    reverse = SequenceMatcher(
        None,
        second,
        first,
        autojunk=False
    ).ratio()

    return (forward + reverse) / 2


# ==================================================
# 3. Token-based Jaccard similarity
# ==================================================

def jaccard_similarity(
    first: str,
    second: str
) -> float:

    first_tokens = set(
        normalize_text(first).split()
    )

    second_tokens = set(
        normalize_text(second).split()
    )

    if not first_tokens or not second_tokens:
        return 0.0

    intersection = (
        first_tokens & second_tokens
    )

    union = (
        first_tokens | second_tokens
    )

    return len(intersection) / len(union)


# ==================================================
# 4. Combined text similarity
# ==================================================

def text_similarity(
    first: str,
    second: str
) -> float:

    sequence_score = sequence_similarity(
        first,
        second
    )

    jaccard_score = jaccard_similarity(
        first,
        second
    )

    score = (
        SEQUENCE_WEIGHT * sequence_score
        + JACCARD_WEIGHT * jaccard_score
    )

    return min(
        1.0,
        max(0.0, score)
    )


# ==================================================
# 5. Exact normalized matching
# ==================================================

def exact_text_match(
    first: str,
    second: str
) -> bool:

    first = normalize_text(first)
    second = normalize_text(second)

    return bool(
        first
        and second
        and first == second
    )
