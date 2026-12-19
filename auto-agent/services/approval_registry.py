
"""
Thread-safe, single-use draft approval registry.

Version: 1.0.0

Prototype implementation.
Not a production authentication system.
"""

import hmac
import time

from dataclasses import dataclass
from threading import RLock
from uuid import uuid4

from database.case_creation_schemas import (
    CaseCreationInput,
    InvestigationDraft
)

from services.case_security import (
    calculate_draft_hash
)


REGISTRY_VERSION = "1.0.0"

DEFAULT_EXPIRY_SECONDS = 900

MAX_PENDING_DRAFTS = 100


# ==================================================
# 1. Controlled errors
# ==================================================

class ApprovalError(RuntimeError):

    def __init__(self, code, message):

        super().__init__(message)

        self.code = code


# ==================================================
# 2. Internal approval record
# ==================================================

@dataclass
class ApprovalRecord:

    draft: InvestigationDraft

    expires_at: float

    state: str = "pending"

    reviewer_id: str | None = None


# ==================================================
# 3. Approval registry
# ==================================================

class ApprovalRegistry:

    def __init__(
        self,
        authorized_reviewers: set[str],
        expiry_seconds: int = DEFAULT_EXPIRY_SECONDS,
        clock=None
    ):

        if not authorized_reviewers:

            raise ValueError(
                "At least one reviewer is required."
            )

        if (
            isinstance(expiry_seconds, bool)
            or not isinstance(expiry_seconds, int)
            or expiry_seconds <= 0
        ):

            raise ValueError(
                "Expiry must be a positive integer."
            )

        self.authorized_reviewers = frozenset(
            authorized_reviewers
        )

        self.expiry_seconds = expiry_seconds

        self._clock = (
            clock if clock is not None
            else time.monotonic
        )

        self._records = {}

        self._lock = RLock()

    # ----------------------------------------------
    # Expire old records
    # ----------------------------------------------

    def _purge_expired(self):

        now = self._clock()

        expired_ids = [
            draft_id
            for draft_id, record
            in self._records.items()

            if now >= record.expires_at
        ]

        for draft_id in expired_ids:

            del self._records[draft_id]

    # ----------------------------------------------
    # Create a pending draft
    # ----------------------------------------------

    def register(
        self,
        case: CaseCreationInput
    ) -> InvestigationDraft:

        with self._lock:

            self._purge_expired()

            if len(self._records) >= MAX_PENDING_DRAFTS:

                raise ApprovalError(
                    "REGISTRY_CAPACITY_EXCEEDED",
                    "Draft registry capacity exceeded."
                )

            draft_id = f"DRAFT-{uuid4().hex}"

            case_copy = (
                CaseCreationInput.model_validate(
                    case.model_dump(mode="python")
                )
            )

            draft = InvestigationDraft(
                draft_id=draft_id,

                draft_hash=calculate_draft_hash(
                    draft_id,
                    case_copy
                ),

                case=case_copy
            )

            self._records[draft_id] = ApprovalRecord(
                draft=draft.model_copy(deep=True),

                expires_at=(
                    self._clock()
                    + self.expiry_seconds
                )
            )

            # Return a separate copy so callers
            # cannot mutate the internal registry.

            return draft.model_copy(deep=True)

    # ----------------------------------------------
    # Retrieve and verify pending record
    # ----------------------------------------------

    def _get_pending_record(
        self,
        draft_id: str,
        draft_hash: str,
        reviewer_id: str
    ) -> ApprovalRecord:

        if reviewer_id not in self.authorized_reviewers:

            raise ApprovalError(
                "UNAUTHORIZED_REVIEWER",
                "Reviewer is not authorized."
            )

        record = self._records.get(draft_id)

        if record is None:

            raise ApprovalError(
                "DRAFT_NOT_FOUND",
                "Draft does not exist or has expired."
            )

        if self._clock() >= record.expires_at:

            record.state = "expired"

            raise ApprovalError(
                "DRAFT_EXPIRED",
                "Draft approval has expired."
            )

        if record.state != "pending":

            raise ApprovalError(
                "DRAFT_NOT_PENDING",
                "Draft has already been processed."
            )

        expected_hash = calculate_draft_hash(
            record.draft.draft_id,
            record.draft.case
        )

        if not isinstance(draft_hash, str):

            raise ApprovalError(
                "DRAFT_HASH_MISMATCH",
                "Invalid draft hash."
            )

        if not hmac.compare_digest(
            expected_hash,
            record.draft.draft_hash
        ):

            raise ApprovalError(
                "DRAFT_INTEGRITY_FAILURE",
                "Stored draft integrity check failed."
            )

        if not hmac.compare_digest(
            expected_hash,
            draft_hash
        ):

            raise ApprovalError(
                "DRAFT_HASH_MISMATCH",
                "Reviewed draft does not match "
                "the stored draft."
            )

        return record

    # ----------------------------------------------
    # Approve and consume atomically
    # ----------------------------------------------

    def approve_and_consume(
        self,
        draft_id: str,
        draft_hash: str,
        reviewer_id: str
    ) -> InvestigationDraft:

        with self._lock:

            record = self._get_pending_record(
                draft_id,
                draft_hash,
                reviewer_id
            )

            record.reviewer_id = reviewer_id

            record.state = "consumed"

            return record.draft.model_copy(
                deep=True
            )

    # ----------------------------------------------
    # Reject draft
    # ----------------------------------------------

    def reject(
        self,
        draft_id: str,
        draft_hash: str,
        reviewer_id: str
    ):

        with self._lock:

            record = self._get_pending_record(
                draft_id,
                draft_hash,
                reviewer_id
            )

            record.reviewer_id = reviewer_id

            record.state = "rejected"

    # ----------------------------------------------
    # Internal status inspection
    # ----------------------------------------------

    def get_state(
        self,
        draft_id: str
    ) -> str | None:

        with self._lock:

            record = self._records.get(draft_id)

            if record is None:

                return None

            if (
                record.state == "pending"
                and self._clock() >= record.expires_at
            ):

                record.state = "expired"

            return record.state
