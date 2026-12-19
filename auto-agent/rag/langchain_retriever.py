
"""
LangChain adapter for the existing automotive
advanced retrieval pipeline.
"""

import logging

from pydantic import ConfigDict, Field

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.callbacks import (
    CallbackManagerForRetrieverRun
)

from advanced_retriever import (
    AutomotiveAdvancedRetriever
)


logger = logging.getLogger(__name__)


class AutomotiveLangChainRetriever(BaseRetriever):

    """
    Wrap the existing automotive retrieval engine
    using LangChain's BaseRetriever interface.
    """

    model_config = ConfigDict(
        arbitrary_types_allowed=True
    )

    engine: AutomotiveAdvancedRetriever = Field(
        exclude=True,
        repr=False
    )

    top_k: int = Field(default=5, ge=1)

    candidate_k: int = Field(default=30, ge=1)

    use_metadata: bool = True

    use_clause_priority: bool = True


    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:

        query = query.strip()

        if not query:
            raise ValueError("Query cannot be empty")

        if self.candidate_k < self.top_k:
            raise ValueError(
                "candidate_k must be >= top_k"
            )

        # Execute the existing retrieval pipeline.

        response = self.engine.retrieve(
            query=query,
            top_k=self.top_k,
            candidate_k=self.candidate_k,
            use_metadata=self.use_metadata,
            use_clause_priority=self.use_clause_priority
        )

        documents = []

        # Convert custom results into LangChain Documents.

        for rank, result in enumerate(
            response["results"],
            start=1
        ):

            metadata = dict(result["metadata"])

            metadata.update({
                "chunk_id": result["chunk_id"],
                "retrieval_rank": rank,
                "retrieval_method": response.get(
                    "retrieval_method"
                ),
                "semantic_rank": result.get(
                    "semantic_rank"
                ),
                "bm25_rank": result.get(
                    "bm25_rank"
                ),
                "similarity_score": result.get(
                    "similarity_score"
                ),
                "bm25_score": result.get(
                    "bm25_score"
                ),
                "rrf_score": result.get(
                    "rrf_score"
                ),
                "reranker_score": result.get(
                    "reranker_score"
                ),
                "exact_clause_match": result.get(
                    "exact_clause_match", False
                ),
                "matched_clauses": result.get(
                    "matched_clauses", []
                )
            })

            document = Document(
                page_content=result["page_content"],
                metadata=metadata
            )

            documents.append(document)

        logger.info(
            "Retrieved %d documents in %.2f ms",
            len(documents),
            response.get("latency_ms", 0)
        )

        return documents


def create_retriever(
    top_k: int = 5,
    candidate_k: int = 30
) -> AutomotiveLangChainRetriever:

    engine = AutomotiveAdvancedRetriever()

    return AutomotiveLangChainRetriever(
        engine=engine,
        top_k=top_k,
        candidate_k=candidate_k,
        use_metadata=True,
        use_clause_priority=True
    )


def display_documents(
    documents: list[Document]
):

    print("\nLANGCHAIN RETRIEVAL RESULTS")
    print("=" * 70)

    print("Output type:", type(documents).__name__)
    print("Documents retrieved:", len(documents))

    if not documents:
        print("No evidence retrieved.")
        return

    print(
        "Document type:",
        type(documents[0]).__name__
    )

    for document in documents:

        metadata = document.metadata

        print("\n" + "-" * 70)

        print(
            "Rank:",
            metadata.get("retrieval_rank")
        )

        print(
            "AIS Code:",
            metadata.get("ais_code")
        )

        print(
            "Title:",
            metadata.get("title")
        )

        print(
            "Page:",
            metadata.get("page_number", "N/A")
        )

        print(
            "Source:",
            metadata.get("source_url")
        )

        print(
            "Chunk ID:",
            metadata.get("chunk_id")
        )

        print(
            "Reranker score:",
            metadata.get("reranker_score")
        )

        print(
            "Exact clause match:",
            metadata.get("exact_clause_match")
        )

        print("\nPASSAGE:")
        print(document.page_content)


def main():

    logging.basicConfig(
        level=logging.INFO
    )

    print("Initializing LangChain retriever...")

    retriever = create_retriever()

    print("Retriever initialized successfully.")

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

            display_documents(documents)

        except Exception as error:

            logger.exception(
                "Retrieval failed: %s", error
            )


if __name__ == "__main__":
    main()
