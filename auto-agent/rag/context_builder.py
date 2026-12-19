
"""
Prepare retrieved LangChain Documents
for grounded automotive RAG generation.
"""

import hashlib
import json
import math
import re
import logging

from langchain_core.documents import Document


logger = logging.getLogger(__name__)


MAX_CONTEXT_CHARS = 12000

# Experimental threshold.
# Must be calibrated using a larger evaluation dataset.

MIN_RERANKER_SCORE = 0.0


def normalize_for_deduplication(text: str) -> str:

    return re.sub(r"\s+", " ", text).strip()


def generate_content_hash(text: str) -> str:

    normalized = normalize_for_deduplication(text)

    return hashlib.sha256(
        normalized.encode("utf-8")
    ).hexdigest()


def build_context(
    documents: list[Document],
    max_context_chars: int = MAX_CONTEXT_CHARS,
    min_reranker_score: float = MIN_RERANKER_SCORE
) -> dict:

    if max_context_chars <= 0:
        raise ValueError(
            "Context budget must be positive"
        )

    if not math.isfinite(min_reranker_score):
        raise ValueError("Invalid score threshold")

    seen_content = {}

    context_blocks = []

    citations = []

    stats = {
        "input_documents": len(documents),
        "accepted_documents": 0,
        "duplicate_documents": 0,
        "low_relevance_documents": 0,
        "invalid_documents": 0,
        "budget_excluded_documents": 0,
        "context_chars": 0
    }

    for document in documents:

        metadata = document.metadata

        text = document.page_content.strip()

        if not text:
            stats["invalid_documents"] += 1
            continue

        # Relevance filtering.

        score = metadata.get("reranker_score")

        try:
            score = float(score)

            if not math.isfinite(score):
                raise ValueError("Non-finite score")

        except (TypeError, ValueError):

            stats["invalid_documents"] += 1
            continue

        if score < min_reranker_score:

            stats["low_relevance_documents"] += 1
            continue

        # Exact content deduplication.

        content_hash = generate_content_hash(text)

        source = {
            "ais_code": metadata.get("ais_code"),
            "title": metadata.get("title"),
            "filename": metadata.get("filename"),
            "page_number": metadata.get("page_number"),
            "table_number": metadata.get("table_number"),
            "section_type": metadata.get("section_type"),
            "sheet_name": metadata.get("sheet_name"),
            "source_url": metadata.get("source_url"),
            "chunk_id": metadata.get("chunk_id")
        }

        if content_hash in seen_content:

            stats["duplicate_documents"] += 1

            existing_citation = seen_content[
                content_hash
            ]

            existing_citation[
                "duplicate_sources"
            ].append(source)

            continue

        # Assign an evidence identifier.

        evidence_id = f"E{len(citations) + 1}"

        citation = {
            "evidence_id": evidence_id,
            **source,
            "retrieval_rank": metadata.get(
                "retrieval_rank"
            ),
            "reranker_score": score,
            "exact_clause_match": metadata.get(
                "exact_clause_match", False
            ),
            "matched_clauses": metadata.get(
                "matched_clauses", []
            ),
            "duplicate_sources": []
        }

        # Format evidence as structured JSON.
        # This keeps source fields and passage separate.

        evidence = {
            "evidence_id": evidence_id,
            "standard": source["ais_code"],
            "title": source["title"],
            "pdf_page": source["page_number"],
            "table_number": source["table_number"],
            "section_type": source["section_type"],
            "sheet_name": source["sheet_name"],
            "passage": text
        }

        block = json.dumps(
            evidence,
            ensure_ascii=False
        )

        # Check context budget.
        # Preserve complete passages.

        proposed_context = "[\n" + ",\n".join(
            context_blocks + [block]
        ) + "\n]"

        if len(proposed_context) > max_context_chars:

            stats["budget_excluded_documents"] += 1
            continue

        context_blocks.append(block)

        citations.append(citation)

        seen_content[content_hash] = citation

        stats["accepted_documents"] += 1

    context = (
        "[\n" + ",\n".join(context_blocks) + "\n]"
        if context_blocks else ""
    )

    stats["context_chars"] = len(context)

    if not documents:

        status = "no_results"

    elif not citations:

        status = "insufficient_evidence"

    else:

        status = "evidence_available"

    return {
        "status": status,
        "context": context,
        "citations": citations,
        "statistics": stats,
        "configuration": {
            "max_context_chars": max_context_chars,
            "min_reranker_score": min_reranker_score
        }
    }


def display_context(response: dict):

    print("\nCONTEXT CONSTRUCTION SUMMARY")
    print("=" * 70)

    print("Status:", response["status"])

    for key, value in response["statistics"].items():

        print(f"{key}: {value}")

    print("\nFORMATTED CONTEXT")
    print("=" * 70)

    print(response["context"] or "No usable context")

    print("\nCITATION REGISTRY")
    print("=" * 70)

    print(json.dumps(
        response["citations"],
        indent=4,
        ensure_ascii=False
    ))


def main():

    from langchain_retriever import create_retriever

    logging.basicConfig(level=logging.INFO)

    print("Initializing retrieval engine...")

    retriever = create_retriever()

    while True:

        query = input(
            "\nEnter automotive query: "
        ).strip()

        if query.lower() in {"exit", "quit"}:
            break

        if not query:
            continue

        try:

            documents = retriever.invoke(query)

            response = build_context(documents)

            display_context(response)

        except Exception as error:

            logger.exception(
                "Context construction failed: %s",
                error
            )


if __name__ == "__main__":
    main()
