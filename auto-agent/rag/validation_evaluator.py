
"""
Evaluate saved structured generation responses.

No retrieval, embeddings or LLM invocation required.
"""

import json
import time

from pathlib import Path
from collections import Counter
from statistics import mean

from response_validator import (
    AutomotiveResponseValidator,
    VALIDATOR_VERSION
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

EVALUATION_DIR = (
    PROJECT_ROOT / "data" / "evaluation"
)

INPUT_FILE = (
    EVALUATION_DIR
    / "structured_generation_results.jsonl"
)

OUTPUT_FILE = (
    EVALUATION_DIR
    / "response_validation_results.jsonl"
)

SUMMARY_FILE = (
    EVALUATION_DIR
    / "response_validation_summary.json"
)


TARGET_PROMPT_VERSION = "1.1.0"


# ==========================================
# 1. LOAD SAVED GENERATION RESULTS
# ==========================================

def load_results():

    records = []

    with INPUT_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:

        for line in file:

            if not line.strip():
                continue

            record = json.loads(line)

            if (
                record.get("prompt_version")
                == TARGET_PROMPT_VERSION
            ):

                records.append(record)

    return records


# ==========================================
# 2. DISPLAY VALIDATION REPORT
# ==========================================

def display_report(record):

    print("\n" + "=" * 70)

    print("Question:", record["question"])

    print(
        "Generation status:",
        record.get("generation_status")
    )

    print(
        "Answer status:",
        record.get("answer_status")
    )

    report = record["validation_report"]

    print(
        "Validation status:",
        report["validation_status"]
    )

    print(
        "Errors:",
        report.get("error_count", 0)
    )

    print(
        "Warnings:",
        report.get("warning_count", 0)
    )

    print(
        "Review issues:",
        report.get("review_count", 0)
    )

    print(
        "Validation latency:",
        f"{record['validation_ms']:.3f} ms"
    )

    print(
        "Automatic release allowed:",
        report.get(
            "automatic_release_allowed",
            False
        )
    )

    print("\nDETECTED ISSUES")

    for issue in report.get("issues", []):

        print(
            f"[{issue['rule_id']}] "
            f"{issue['severity'].upper()}"
        )

        print(
            "Field:",
            issue["field"]
        )

        print(
            "Message:",
            issue["message"]
        )

        print(
            "Evidence:",
            issue["evidence_ids"]
        )

        print()


# ==========================================
# 3. MAIN EVALUATION
# ==========================================

def main():

    validator = AutomotiveResponseValidator()

    records = load_results()

    if not records:

        raise ValueError(
            "No records found for prompt version "
            + TARGET_PROMPT_VERSION
        )

    print(
        "Loaded generation records:",
        len(records)
    )

    results = []

    status_counts = Counter()

    rule_counts = Counter()

    severity_counts = Counter()

    latencies = []


    for record in records:

        response = record.get(
            "structured_response"
        )

        start = time.perf_counter()


        if (
            not record.get(
                "schema_validation_passed"
            )
            or response is None
        ):

            report = {
                "validation_status": "skipped",

                "reason": (
                    "No schema-valid structured response."
                ),

                "issues": [],

                "automatic_release_allowed": False
            }

        else:

            try:

                report = validator.validate(
                    response=response,

                    citations=record.get(
                        "citations", []
                    ),

                    generation_context=record.get(
                        "generation_context", ""
                    )
                )

            except Exception as error:

                report = {
                    "validation_status": (
                        "validation_error"
                    ),

                    "error_type": type(error).__name__,

                    "issues": [],

                    "automatic_release_allowed": False
                }


        validation_ms = (
            time.perf_counter() - start
        ) * 1000


        if report["validation_status"] not in {
            "skipped",
            "validation_error"
        }:

            latencies.append(
                validation_ms
            )


        output = {
            "question": record["question"],

            "source_timestamp": record.get(
                "timestamp"
            ),

            "prompt_version": record.get(
                "prompt_version"
            ),

            "schema_version": record.get(
                "schema_version"
            ),

            "generation_status": record.get(
                "status"
            ),

            "answer_status": record.get(
                "answer_status"
            ),

            "llm_called": record.get(
                "llm_called"
            ),

            "structured_response": response,

            "validation_report": report,

            "validation_ms": validation_ms
        }

        results.append(output)

        status_counts[
            report["validation_status"]
        ] += 1

        for issue in report.get(
            "issues", []
        ):

            rule_counts[
                issue["rule_id"]
            ] += 1

            severity_counts[
                issue["severity"]
            ] += 1

        display_report(output)


    # ======================================
    # 4. SAVE RESULTS
    # ======================================

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        for result in results:

            file.write(
                json.dumps(
                    result,
                    ensure_ascii=False
                ) + "\n"
            )


    llm_records = [
        result
        for result in results
        if result.get("llm_called")
    ]

    llm_status_counts = Counter(
        result["validation_report"][
            "validation_status"
        ]
        for result in llm_records
    )

    summary = {
        "validator_version": VALIDATOR_VERSION,

        "prompt_version": TARGET_PROMPT_VERSION,

        "total_records": len(results),

        "llm_generated_records": len(
            llm_records
        ),

        "validation_status_counts": dict(
            status_counts
        ),

        "llm_validation_status_counts": dict(
            llm_status_counts
        ),

        "issue_counts_by_rule": dict(
            rule_counts
        ),

        "issue_counts_by_severity": dict(
            severity_counts
        ),

        "mean_validation_ms": (
            mean(latencies)
            if latencies
            else None
        ),

        "automatic_release_count": sum(
            result["validation_report"].get(
                "automatic_release_allowed",
                False
            )
            for result in results
        ),

        "semantic_verification": "not_performed"
    }

    SUMMARY_FILE.write_text(
        json.dumps(
            summary,
            indent=4
        ),
        encoding="utf-8"
    )

    print("\nVALIDATION EVALUATION SUMMARY")

    print("=" * 70)

    print(
        json.dumps(
            summary,
            indent=4
        )
    )

    print(
        "\nDetailed results:",
        OUTPUT_FILE
    )

    print(
        "Summary:",
        SUMMARY_FILE
    )


if __name__ == "__main__":
    main()
