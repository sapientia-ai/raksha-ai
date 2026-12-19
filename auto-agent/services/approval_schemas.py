"""
Application-controlled approval schemas.

Version: 1.0.0
"""

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from database.case_creation_schemas import InvestigationDraft


APPROVAL_SCHEMA_VERSION = "1.0.0"


class ApprovalStatus(str, Enum):

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    EXECUTING = "executing"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"


class ActorContext(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True
    )

    actor_id: str = Field(
        min_length=1,
        max_length=100
    )

    session_id: str = Field(
        min_length=1,
        max_length=100
    )

    role: Literal[
        "engineer",
        "reviewer",
        "viewer"
    ]


class ApprovalRecord(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    draft: InvestigationDraft

    owner_id: str

    session_id: str

    status: ApprovalStatus = ApprovalStatus.PENDING

    created_at: datetime

    expires_at: datetime

    approved_by: str | None = None

    approved_at: datetime | None = None

    completed_at: datetime | None = None

    case_id: str | None = None


class AuditEvent(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True
    )

    event_id: str

    timestamp: datetime

    event_type: str

    actor_id: str

    session_id: str

    draft_id: str | None = None

    outcome: str

    error_code: str | None = None

    case_id: str | None = None