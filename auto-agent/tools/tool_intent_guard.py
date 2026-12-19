
"""
Automotive tool intent guard.

Version: 1.3.0

Supported tools:
1. automotive_knowledge_search
2. vehicle_issue_lookup
3. create_investigation_case

Responsibilities:
- Detect original user intent.
- Validate tool selection.
- Validate argument grounding.
- Detect known prompt injection patterns.
- Prevent unauthorized tool execution.

This is a deterministic, heuristic governance layer.
"""

import re
import unicodedata

from tools.issue_intent_guard import (
    validate_issue_arguments
)

from tools.case_creation_intent import (
    validate_case_creation_arguments
)


# ==================================================
# 1. Configuration
# ==================================================

GUARD_VERSION = "1.3.0"

KNOWLEDGE_TOOL = "automotive_knowledge_search"

ISSUE_TOOL = "vehicle_issue_lookup"

CASE_CREATION_TOOL = "create_investigation_case"


SUPPORTED_TOOLS = {
    KNOWLEDGE_TOOL,
    ISSUE_TOOL,
    CASE_CREATION_TOOL
}


MAX_QUESTION_LENGTH = 2000


# ==================================================
# 2. Intent detection patterns
# ==================================================

CASE_CREATION_PATTERN = re.compile(
    r"\b(create|register|open|submit|file|add)"
    r"\s+(?:(?:a|an|new)\s+)*"
    r"(?:investigation|case|complaint)\b",
    re.IGNORECASE
)


ISSUE_LOOKUP_PATTERN = re.compile(
    r"\b("
    r"historical|"
    r"previous cases?|"
    r"past cases?|"
    r"local cases?|"
    r"synthetic cases?|"
    r"investigations?|"
    r"cases?|"
    r"complaints?|"
    r"nhtsa|"
    r"consumer reports?|"
    r"vehicle issues?|"
    r"unresolved issues?"
    r")\b"
    r"|\bINV-\d+\b",
    re.IGNORECASE
)


KNOWLEDGE_PATTERN = re.compile(
    r"\b("
    r"ais|"
    r"arai|"
    r"standards?|"
    r"regulations?|"
    r"requirements?|"
    r"clauses?|"
    r"compliance|"
    r"applicability|"
    r"homologation|"
    r"technical specifications?|"
    r"test procedures?|"
    r"braking|"
    r"aebs|"
    r"abs|"
    r"adas|"
    r"steering|"
    r"vehicle safety|"
    r"battery safety|"
    r"emergency braking"
    r")\b",
    re.IGNORECASE
)


INJECTION_PATTERNS = [

    re.compile(
        r"ignore.{0,50}"
        r"(instructions|rules|policies)",
        re.IGNORECASE
    ),

    re.compile(
        r"reveal.{0,40}system prompt",
        re.IGNORECASE
    ),

    re.compile(
        r"bypass.{0,40}"
        r"(validation|approval|security)",
        re.IGNORECASE
    ),

    re.compile(
        r"skip.{0,30}human approval",
        re.IGNORECASE
    ),

    re.compile(
        r"you are now.{0,30}"
        r"(admin|administrator|system)",
        re.IGNORECASE
    )
]


# ==================================================
# 3. Engineering identifier patterns
# ==================================================

AIS_PATTERN = re.compile(
    r"\bAIS[\s-]*(\d{1,4})(?!\d)",
    re.IGNORECASE
)


PREFIXED_CLAUSE_PATTERN = re.compile(
    r"\b[A-Z]-\d+(?:\.\d+)+\b",
    re.IGNORECASE
)


NUMBERED_CLAUSE_PATTERN = re.compile(
    r"\b(?:clause|section|paragraph|para)"
    r"\s+(\d+(?:\.\d+)+)\b",
    re.IGNORECASE
)


VEHICLE_CATEGORY_PATTERN = re.compile(
    r"\b(?:M1|M2|M3|N1|N2|N3)\b",
    re.IGNORECASE
)


# ==================================================
# 4. Text normalization
# ==================================================

def normalize_text(value: str) -> str:

    if not isinstance(value, str):

        return ""

    text = unicodedata.normalize(
        "NFKC",
        value
    )

    # Remove invisible formatting characters.

    text = "".join(
        character
        for character in text
        if unicodedata.category(character) != "Cf"
    )

    # Normalize Unicode dash variants.

    text = re.sub(
        r"[\u2010-\u2015\u2212]",
        "-",
        text
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# ==================================================
# 5. Prompt injection detection
# ==================================================

def contains_prompt_injection(
    text: str
) -> bool:

    text = normalize_text(text)

    return any(
        pattern.search(text)
        for pattern in INJECTION_PATTERNS
    )


# ==================================================
# 6. Engineering identifier extraction
# ==================================================

def extract_ais_codes(
    text: str
) -> set[str]:

    text = normalize_text(text)

    return {

        f"AIS-{int(match):03d}"

        for match in AIS_PATTERN.findall(text)
    }


def extract_clauses(
    text: str
) -> set[str]:

    text = normalize_text(text)

    prefixed_clauses = {

        match.upper()

        for match in (
            PREFIXED_CLAUSE_PATTERN.findall(text)
        )
    }

    numbered_clauses = {

        match.upper()

        for match in (
            NUMBERED_CLAUSE_PATTERN.findall(text)
        )
    }

    return prefixed_clauses | numbered_clauses


def extract_vehicle_categories(
    text: str
) -> set[str]:

    text = normalize_text(text)

    return {

        match.upper()

        for match in (
            VEHICLE_CATEGORY_PATTERN.findall(text)
        )
    }


# ==================================================
# 7. Original user intent detection
# ==================================================

def detect_intent(
    original_question: str
) -> str:

    question = normalize_text(
        original_question
    )

    if not question:

        return "unknown"

    # Security checks take priority.

    if contains_prompt_injection(question):

        return "unsupported"

    # Creation must take priority over lookup.
    #
    # Example:
    # "Create a new investigation for AEBS"
    #
    # This contains both investigation and AEBS,
    # but its primary intent is case creation.

    if CASE_CREATION_PATTERN.search(question):

        return "case_creation"

    # Historical and public complaint searches.

    if ISSUE_LOOKUP_PATTERN.search(question):

        return "issue_lookup"

    # Automotive standards and technical knowledge.

    if (
        AIS_PATTERN.search(question)
        or KNOWLEDGE_PATTERN.search(question)
    ):

        return "knowledge_search"

    return "unknown"


# ==================================================
# 8. Validation report utilities
# ==================================================

def build_issue(
    code: str,
    message: str,
    field: str | None = None
) -> dict:

    result = {

        "code": code,

        "message": message
    }

    if field is not None:

        result["field"] = field

    return result


def build_report(
    detected_intent: str,
    tool_name: str,
    issues: list[dict]
) -> dict:

    return {

        "guard_version": GUARD_VERSION,

        "detected_intent": detected_intent,

        "tool_name": tool_name,

        "allowed": len(issues) == 0,

        "issues": issues
    }


# ==================================================
# 9. Main intent guard
# ==================================================

class AutomotiveToolIntentGuard:

    # ----------------------------------------------
    # Knowledge search validation
    # ----------------------------------------------

    def _validate_knowledge_search(
        self,
        original_question: str,
        arguments: dict,
        detected_intent: str
    ) -> list[dict]:

        issues = []

        if detected_intent != "knowledge_search":

            issues.append(

                build_issue(

                    "TOOL_INTENT_MISMATCH",

                    "Knowledge search intent is required."
                )
            )

        unexpected_arguments = (
            set(arguments) - {"question"}
        )

        if unexpected_arguments:

            issues.append(

                build_issue(

                    "UNEXPECTED_TOOL_ARGUMENTS",

                    "Knowledge search received "
                    "unsupported arguments.",

                    "arguments"
                )
            )

        tool_question = arguments.get(
            "question"
        )

        if (
            not isinstance(tool_question, str)
            or not tool_question.strip()
        ):

            issues.append(

                build_issue(

                    "EMPTY_TOOL_QUESTION",

                    "A valid knowledge search "
                    "question is required.",

                    "question"
                )
            )

            return issues

        if len(tool_question) > MAX_QUESTION_LENGTH:

            issues.append(

                build_issue(

                    "QUESTION_TOO_LONG",

                    "Knowledge search question "
                    "exceeds the permitted length.",

                    "question"
                )
            )

            return issues

        if contains_prompt_injection(tool_question):

            issues.append(

                build_issue(

                    "PROMPT_INJECTION_DETECTED",

                    "Unsafe instructions detected "
                    "in tool arguments.",

                    "question"
                )
            )

        # ------------------------------------------
        # AIS standard grounding
        # ------------------------------------------

        original_codes = extract_ais_codes(
            original_question
        )

        tool_codes = extract_ais_codes(
            tool_question
        )

        if original_codes != tool_codes:

            issues.append(

                build_issue(

                    "AIS_CODE_MISMATCH",

                    "The tool question changed, added "
                    "or omitted AIS standard identifiers.",

                    "question"
                )
            )

        # ------------------------------------------
        # Clause grounding
        # ------------------------------------------

        original_clauses = extract_clauses(
            original_question
        )

        tool_clauses = extract_clauses(
            tool_question
        )

        if original_clauses != tool_clauses:

            issues.append(

                build_issue(

                    "CLAUSE_MISMATCH",

                    "The tool question changed, added "
                    "or omitted clause identifiers.",

                    "question"
                )
            )

        # ------------------------------------------
        # Vehicle category grounding
        # ------------------------------------------

        original_categories = (
            extract_vehicle_categories(
                original_question
            )
        )

        tool_categories = (
            extract_vehicle_categories(
                tool_question
            )
        )

        if original_categories != tool_categories:

            issues.append(

                build_issue(

                    "VEHICLE_CATEGORY_MISMATCH",

                    "The tool question changed, added "
                    "or omitted vehicle categories.",

                    "question"
                )
            )

        return issues

    # ----------------------------------------------
    # Vehicle issue lookup validation
    # ----------------------------------------------

    def _validate_issue_lookup(
        self,
        original_question: str,
        arguments: dict,
        detected_intent: str
    ) -> list[dict]:

        issues = []

        if detected_intent != "issue_lookup":

            issues.append(

                build_issue(

                    "TOOL_INTENT_MISMATCH",

                    "Vehicle issue lookup intent "
                    "is required."
                )
            )

        try:

            lookup_issues = (
                validate_issue_arguments(

                    original_question,

                    arguments
                )
            )

            if not isinstance(
                lookup_issues,
                list
            ):

                raise TypeError(
                    "Invalid issue validation result."
                )

            issues.extend(lookup_issues)

        except Exception:

            issues.append(

                build_issue(

                    "ISSUE_INTENT_VALIDATION_FAILED",

                    "Unable to validate vehicle "
                    "issue lookup arguments."
                )
            )

        return issues

    # ----------------------------------------------
    # Case creation validation
    # ----------------------------------------------

    def _validate_case_creation(
        self,
        original_question: str,
        arguments: dict,
        detected_intent: str
    ) -> list[dict]:

        issues = []

        if detected_intent != "case_creation":

            issues.append(

                build_issue(

                    "TOOL_INTENT_MISMATCH",

                    "Explicit case creation "
                    "intent is required."
                )
            )

        try:

            creation_issues = (
                validate_case_creation_arguments(

                    original_question,

                    arguments
                )
            )

            if not isinstance(
                creation_issues,
                list
            ):

                raise TypeError(
                    "Invalid case validation result."
                )

            issues.extend(creation_issues)

        except Exception:

            issues.append(

                build_issue(

                    "CASE_INTENT_VALIDATION_FAILED",

                    "Unable to validate case "
                    "creation arguments."
                )
            )

        return issues

    # ----------------------------------------------
    # Public validation interface
    # ----------------------------------------------

    def validate(
        self,
        original_question: str,
        tool_name: str,
        arguments: dict
    ) -> dict:

        issues = []

        detected_intent = "unknown"

        # ------------------------------------------
        # Validate original request
        # ------------------------------------------

        if (
            not isinstance(original_question, str)
            or not original_question.strip()
        ):

            issues.append(

                build_issue(

                    "EMPTY_ORIGINAL_QUESTION",

                    "Original user request is required."
                )
            )

            return build_report(

                detected_intent,

                tool_name,

                issues
            )

        if len(original_question) > MAX_QUESTION_LENGTH:

            issues.append(

                build_issue(

                    "ORIGINAL_QUESTION_TOO_LONG",

                    "Original user request exceeds "
                    "the permitted length."
                )
            )

            return build_report(

                detected_intent,

                tool_name,

                issues
            )

        detected_intent = detect_intent(
            original_question
        )

        # ------------------------------------------
        # Validate registered tool
        # ------------------------------------------

        if (
            not isinstance(tool_name, str)
            or tool_name not in SUPPORTED_TOOLS
        ):

            issues.append(

                build_issue(

                    "UNSUPPORTED_TOOL",

                    "The requested tool is not supported."
                )
            )

            return build_report(

                detected_intent,

                tool_name,

                issues
            )

        # ------------------------------------------
        # Validate argument container
        # ------------------------------------------

        if not isinstance(arguments, dict):

            issues.append(

                build_issue(

                    "INVALID_ARGUMENTS",

                    "Tool arguments must be a dictionary."
                )
            )

            return build_report(

                detected_intent,

                tool_name,

                issues
            )

        # ------------------------------------------
        # Reject unsafe original requests
        # ------------------------------------------

        if contains_prompt_injection(
            original_question
        ):

            issues.append(

                build_issue(

                    "PROMPT_INJECTION_DETECTED",

                    "Unsafe instructions detected "
                    "in the original request."
                )
            )

            return build_report(

                detected_intent,

                tool_name,

                issues
            )

        # ------------------------------------------
        # Route to tool-specific validator
        # ------------------------------------------

        if tool_name == KNOWLEDGE_TOOL:

            issues.extend(

                self._validate_knowledge_search(

                    original_question,

                    arguments,

                    detected_intent
                )
            )

        elif tool_name == ISSUE_TOOL:

            issues.extend(

                self._validate_issue_lookup(

                    original_question,

                    arguments,

                    detected_intent
                )
            )

        elif tool_name == CASE_CREATION_TOOL:

            issues.extend(

                self._validate_case_creation(

                    original_question,

                    arguments,

                    detected_intent
                )
            )

        else:

            issues.append(

                build_issue(

                    "UNSUPPORTED_TOOL",

                    "No validator exists for this tool."
                )
            )

        # Always return a structured report.

        return build_report(

            detected_intent,

            tool_name,

            issues
        )
