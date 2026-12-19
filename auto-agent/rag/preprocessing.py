
"""
Text preprocessing for automotive technical documents.

Preserves engineering units, regulatory references,
clause numbers, mathematical symbols and table structure.
"""

import re
import unicodedata


def clean_text(text: str) -> str:

    if not text:
        return ""

    # Normalize Unicode without aggressive
    # compatibility transformations
    text = unicodedata.normalize("NFC", text)

    # Normalize line endings
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Normalize non-breaking spaces
    text = text.replace("\u00a0", " ")

    # Normalize common PDF ligatures
    ligatures = {
        "ﬁ": "fi",
        "ﬂ": "fl",
        "ﬀ": "ff",
        "ﬃ": "ffi",
        "ﬄ": "ffl"
    }

    for original, replacement in ligatures.items():
        text = text.replace(original, replacement)

    # Remove invisible control characters
    # while preserving newlines and tabs
    text = re.sub(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]",
        "",
        text
    )

    # Normalize horizontal whitespace
    text = re.sub(r"[ \t]+", " ", text)

    # Remove leading/trailing spaces per line
    text = "\n".join(
        line.strip()
        for line in text.split("\n")
    )

    # Reduce excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def is_valid_text(text: str) -> bool:

    if not text or not text.strip():
        return False

    # Reject content containing no letters or numbers
    return any(
        character.isalnum()
        for character in text
    )

def identify_noise(text: str, metadata: dict):
# added this function to handle short chkunks that are likely noise, such as standalone page numbers or AIS identifiers.

    text = text.strip()

    # Apply these rules only to PDF chunks.
    # Word tables may contain meaningful numeric values.
    if metadata.get("file_type") != "PDF":
        return None

    # Possible standalone page numbers
    if re.fullmatch(r"\d{1,4}", text):
        return "numeric_only"

    # Possible pagination: 26/35, 37/46
    if re.fullmatch(r"\d{1,4}\s*/\s*\d{1,4}", text):
        return "pagination_candidate"

    # Standalone AIS identifiers:
    # AIS-000, AIS 001 / 2001
    if re.fullmatch(
        r"AIS[\s-]*\d{1,4}(?:\s*/\s*\d{4})?",
        text,
        flags=re.IGNORECASE
    ):
        return "standalone_ais_identifier"

    return None

if __name__ == "__main__":

    sample = """
    AIS-007     Technical Specification

    4.2.1     Vehicle speed ≥ 50 km/h.



    Temperature:   25 ± 2 °C

    Parameter | Value | Unit
    Speed     | 50    | km/h
    """

    print("ORIGINAL TEXT:")
    print(sample)

    print("\nCLEANED TEXT:")
    print(clean_text(sample))
