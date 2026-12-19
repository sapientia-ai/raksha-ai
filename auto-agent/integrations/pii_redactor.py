
"""
Deterministic pattern-based PII redaction.

This is a baseline privacy control.
It does not guarantee complete anonymization.
"""

import re

from collections import Counter


REDACTOR_VERSION = "1.0.0"


PII_PATTERNS = {

    "URL": re.compile(
        r"https?://[^\s<>\"']+",
        re.IGNORECASE
    ),

    "EMAIL": re.compile(
        r"\b[A-Za-z0-9._%+-]+"
        r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
    ),

    "VIN": re.compile(
        r"(?<![A-Z0-9])"
        r"[A-HJ-NPR-Z0-9]{17}"
        r"(?![A-Z0-9])",
        re.IGNORECASE
    ),

    "SSN": re.compile(
        r"\b\d{3}-\d{2}-\d{4}\b"
    ),

    "PHONE": re.compile(
        r"(?<!\d)"
        r"(?:\+?1[\s.-]?)?"
        r"(?:\(\d{3}\)|\d{3})"
        r"[\s.-]?\d{3}"
        r"[\s.-]?\d{4}"
        r"(?!\d)"
    ),

    "IP_ADDRESS": re.compile(
        r"\b(?:\d{1,3}\.){3}\d{1,3}\b"
    )
}


class PIIRedactor:

    def redact(self, text: str | None) -> dict:

        if text is None:

            return {
                "text": None,
                "redaction_count": 0,
                "redaction_types": {},
                "redaction_status": (
                    "pattern_redaction_applied"
                )
            }

        if not isinstance(text, str):

            raise TypeError(
                "PII redaction requires text."
            )

        redacted_text = text

        counts = Counter()

        for pii_type, pattern in PII_PATTERNS.items():

            replacement = f"[{pii_type}]"

            redacted_text, count = pattern.subn(
                replacement,
                redacted_text
            )

            if count:

                counts[pii_type] += count

        return {

            "text": redacted_text,

            "redaction_count": sum(
                counts.values()
            ),

            "redaction_types": dict(counts),

            "redaction_status": (
                "pattern_redaction_applied"
            )
        }
