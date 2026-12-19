
"""
Pydantic input schemas for automotive agent tools.
"""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)


MAX_QUESTION_CHARS = 2000


class KnowledgeSearchInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    question: str = Field(
        min_length=1,
        max_length=MAX_QUESTION_CHARS,
        description=(
            "A specific automotive engineering "
            "or regulatory question. Preserve "
            "standard identifiers, clause numbers, "
            "vehicle categories and technical "
            "conditions from the user's request."
        )
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:

        if not value.strip():

            raise ValueError(
                "Question cannot be empty."
            )

        if any(
            ord(char) < 32
            and char not in "\n\r\t"
            for char in value
        ):

            raise ValueError(
                "Invalid control characters."
            )

        return value


from pydantic import model_validator

from services.investigation_schemas import (
    UnifiedIssueSearchInput
)


class VehicleIssueLookupInput(UnifiedIssueSearchInput):
    """
    Retrieve local automotive investigations,
    public NHTSA complaints, or both.

    Public retrieval requires an explicitly
    supplied make, model and model year.
    """

    @model_validator(mode="after")
    def validate_tool_limits(self):

        for query in [
            self.local_query,
            self.public_query
        ]:

            if query is not None and query.limit > 10:

                raise ValueError(
                    "Maximum 10 results per source "
                    "are permitted through this tool."
                )

        return self
