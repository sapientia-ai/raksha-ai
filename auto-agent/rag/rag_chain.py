
"""
LCEL-based automotive RAG chain.

Project:
    Automotive Engineering Issue Investigation Agent

Responsibilities:
    - Validate incoming requests.
    - Compose the existing RAG pipeline using LCEL.
    - Expose internal and public chain interfaces.
    - Enforce response release boundaries.
    - Support LangChain Runnable configuration.
    - Reuse initialized models and retrievers.

The public chain is intended for agent and tool integration.
"""

from performance_timing import timed, timed_call

import logging

from copy import deepcopy
from threading import Lock

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)

from langchain_core.runnables import (
    Runnable,
    RunnableLambda
)

from validated_generation import (
    AutomotiveValidatedGenerator
)


logger = logging.getLogger(__name__)


CHAIN_VERSION = "1.0.0"

MAX_QUESTION_CHARS = 2000


# ==========================================
# 1. INPUT SCHEMA
# ==========================================

class RAGRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    question: str = Field(
        min_length=1,
        max_length=MAX_QUESTION_CHARS,
        description=(
            "Automotive engineering or "
            "regulatory knowledge question."
        )
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:

        if not value.strip():

            raise ValueError(
                "Question cannot be empty."
            )

        # Reject unexpected control characters.
        # Normal line breaks and tabs are allowed.

        if any(
            ord(char) < 32
            and char not in "\n\r\t"
            for char in value
        ):

            raise ValueError(
                "Question contains invalid "
                "control characters."
            )

        return value


# ==========================================
# 2. INPUT VALIDATION
# ==========================================

def validate_input(payload: dict) -> dict:

    request = RAGRequest.model_validate(
        payload
    )

    return request.model_dump()


# ==========================================
# 3. SAFE FAILURE RESPONSE
# ==========================================

def build_safe_failure(
    question: str,
    error_type: str
) -> dict:

    return {
        "question": question,

        "chain_version": CHAIN_VERSION,

        "status": "pipeline_error",

        "error_type": error_type,

        "schema_validation_passed": False,

        "evidence_validation_status": (
            "not_performed"
        ),

        "automatic_release_allowed": False,

        "requires_human_review": True,

        "release_status": "blocked",

        "public_response": {
            "status": "blocked",

            "answer_status": None,

            "message": (
                "The engineering knowledge "
                "pipeline could not complete "
                "the request."
            ),

            "response": None,

            "citations": [],

            "validation_status": (
                "not_performed"
            ),

            "semantic_verification": (
                "not_performed"
            ),

            "regulatory_compliance_verified": False
        }
    }


# ==========================================
# 4. PUBLIC RESPONSE PROJECTION
# ==========================================

def project_public_response(
    result: dict
) -> dict:

    public = result.get("public_response")

    validation_status = result.get(
        "evidence_validation_status",
        "not_performed"
    )

    # Fail closed if the expected response
    # envelope is missing.

    if not isinstance(public, dict):

        public = {}


    release_allowed = (
        result.get(
            "automatic_release_allowed"
        ) is True

        and result.get(
            "release_status"
        ) == "released"

        and result.get("status") in {
            "validated_response",
            "safe_abstention"
        }

        and validation_status in {
            "passed",
            "not_applicable"
        }

        and public.get("status") == "released"

        and public.get("validation_status")
        == validation_status

        and isinstance(
            public.get("response"),
            dict
        )
    )


    if not release_allowed:

        # Do not forward arbitrary generated
        # messages or internal error details.

        return {
            "status": "blocked",

            "answer_status": None,

            "message": (
                "The response is unavailable "
                "or requires engineering review."
            ),

            "response": None,

            "citations": [],

            "validation_status": (
                validation_status
            ),

            "semantic_verification": (
                "not_performed"
            ),

            "regulatory_compliance_verified": False
        }


    # Explicit allowlist of public fields.
    # Do not expose the entire internal result.

    return {
        "status": "released",

        "answer_status": public.get(
            "answer_status"
        ),

        "response": deepcopy(
            public["response"]
        ),

        "citations": deepcopy(
            public.get("citations", [])
        ),

        "validation_status": (
            validation_status
        ),

        "semantic_verification": (
            "not_performed"
        ),

        "regulatory_compliance_verified": False
    }


# ==========================================
# 5. LCEL CHAIN BUILDER
# ==========================================

class AutomotiveRAGChain:

    def __init__(
        self,
        pipeline: AutomotiveValidatedGenerator
    ):

        self.pipeline = pipeline

        # Serialize pipeline execution because
        # the local models and retrievers are
        # shared between requests.

        self.execution_lock = Lock()


        # ----------------------------------
        # LCEL RUNNABLE COMPONENTS
        # ----------------------------------

        self.input_runnable = RunnableLambda(
            validate_input,
            name="validate_rag_input"
        )

        self.pipeline_runnable = RunnableLambda(
            self.execute_pipeline,
            name="automotive_validated_generation"
        )

        self.public_projection = RunnableLambda(
            project_public_response,
            name="project_public_response"
        )


        # ----------------------------------
        # INTERNAL LCEL CHAIN
        # ----------------------------------

        self.internal_chain = (
            self.input_runnable
            | self.pipeline_runnable
        ).with_types(
            input_type=RAGRequest,
            output_type=dict
        ).with_config(
            {
                "run_name": "automotive_rag_internal",
                "tags": [
                    "automotive",
                    "rag",
                    "internal"
                ],
                "metadata": {
                    "chain_version": CHAIN_VERSION
                }
            }
        )


        # ----------------------------------
        # PUBLIC LCEL CHAIN
        # ----------------------------------

        self.public_chain = (
            self.internal_chain
            | self.public_projection
        ).with_types(
            input_type=RAGRequest,
            output_type=dict
        ).with_config(
            {
                "run_name": "automotive_rag_public",
                "tags": [
                    "automotive",
                    "rag",
                    "public"
                ],
                "metadata": {
                    "chain_version": CHAIN_VERSION
                }
            }
        )


    # ======================================
    # 6. PIPELINE EXECUTION
    # ======================================

    def execute_pipeline(
        self,
        payload: dict
    ) -> dict:

        question = payload["question"]

        try:

            with self.execution_lock:

                result = self.pipeline.generate(
                    question
                )

            if not isinstance(result, dict):

                raise TypeError(
                    "Pipeline must return a dictionary."
                )

            result["chain_version"] = (
                CHAIN_VERSION
            )

            return result

        except Exception as error:

            logger.error(
                "RAG pipeline execution failed: %s",
                type(error).__name__
            )

            return build_safe_failure(
                question=question,
                error_type=type(error).__name__
            )


    # ======================================
    # 7. PUBLIC EXECUTION INTERFACE
    # ======================================

    def invoke(
        self,
        question: str,
        config=None
    ) -> dict:

        return self.public_chain.invoke(
            {"question": question},
            config=config
        )


    # ======================================
    # 8. INTERNAL EXECUTION INTERFACE
    # ======================================

    def invoke_internal(
        self,
        question: str,
        config=None
    ) -> dict:

        return self.internal_chain.invoke(
            {"question": question},
            config=config
        )


    # ======================================
    # 9. RUNNABLE ACCESS
    # ======================================

    def get_public_chain(self) -> Runnable:

        return self.public_chain


    def get_internal_chain(self) -> Runnable:

        return self.internal_chain


# ==========================================
# 10. FACTORY FUNCTION
# ==========================================

@timed('chain.initialize')
def create_rag_chain(
    top_k: int = 5,
    candidate_k: int = 30,
    provider: str | None = None
) -> AutomotiveRAGChain:

    """
    Initialize all RAG components once.

    The returned chain should be reused
    across multiple requests.
    """

    if top_k < 1:

        raise ValueError(
            "top_k must be at least 1."
        )

    if candidate_k < top_k:

        raise ValueError(
            "candidate_k must be greater than "
            "or equal to top_k."
        )


    # Lazy imports prevent model initialization
    # when running mock-based chain tests.

    from llm_config import create_llm

    from langchain_retriever import (
        create_retriever
    )

    from structured_generation import (
        AutomotiveStructuredGenerator
    )

    from response_validator import (
        AutomotiveResponseValidator
    )


    logger.info(
        "Initializing automotive RAG chain."
    )


    # Step 1: Initialize LLM.

    llm = timed_call('llm.initialize', create_llm, 
        provider=provider
    )


    # Step 2: Initialize retriever.

    retriever = timed_call('retriever.initialize', create_retriever, 
        top_k=top_k,
        candidate_k=candidate_k
    )


    # Step 3: Initialize structured generator.

    generator = timed_call('generator.initialize', AutomotiveStructuredGenerator, 
        retriever=retriever,
        llm=llm
    )


    # Step 4: Initialize validator.

    validator = AutomotiveResponseValidator()


    # Step 5: Initialize validated pipeline.

    pipeline = AutomotiveValidatedGenerator(
        generator=generator,
        validator=validator
    )


    # Step 6: Compose LCEL chain.

    chain = AutomotiveRAGChain(
        pipeline=pipeline
    )

    logger.info(
        "Automotive RAG chain initialized."
    )

    return chain
