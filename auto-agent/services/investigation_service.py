
"""
Unified investigation retrieval service.

Coordinates local SQLite and public NHTSA
retrieval with independent failure handling.
"""

import sqlite3

from time import perf_counter

from pydantic import ValidationError

from database.issue_repository import (
    AutomotiveIssueRepository
)

from database.repository_schemas import (
    IssueSearchResponse
)

from integrations.nhtsa_service import (
    NHTSAComplaintService
)

from integrations.nhtsa_schemas import (
    NHTSAComplaintSearchResponse
)

from integrations.nhtsa_exceptions import (
    NHTSAError
)

from services.investigation_schemas import (
    UnifiedIssueSearchInput,
    SourceExecutionResult,
    UnifiedIssueSearchResponse
)


SERVICE_VERSION = "1.0.0"


class UnifiedInvestigationService:

    def __init__(

        self,

        repository=None,

        nhtsa_service=None
    ):

        # Lazy initialization prevents failure
        # of an unused source from blocking
        # the requested source.

        self._repository = repository

        self._nhtsa_service = nhtsa_service

        self._owns_nhtsa_service = (
            nhtsa_service is None
        )

    # ======================================
    # 1. LAZY SOURCE INITIALIZATION
    # ======================================

    def _get_repository(self):

        if self._repository is None:

            self._repository = (
                AutomotiveIssueRepository()
            )

        return self._repository

    def _get_nhtsa_service(self):

        if self._nhtsa_service is None:

            self._nhtsa_service = (
                NHTSAComplaintService()
            )

        return self._nhtsa_service

    # ======================================
    # 2. COMMON RESULT HELPERS
    # ======================================

    @staticmethod
    def _elapsed_ms(start):

        return round(

            (perf_counter() - start) * 1000,

            3
        )

    @staticmethod
    def _not_requested(source):

        return SourceExecutionResult(

            source=source,

            status="not_requested",

            total_matches=0,

            result_count=0,

            latency_ms=0
        )

    def _error_result(

        self,

        source,

        start,

        error_code,

        error_message
    ):

        return SourceExecutionResult(

            source=source,

            status="error",

            total_matches=0,

            result_count=0,

            latency_ms=self._elapsed_ms(start),

            error_code=error_code,

            error_message=error_message
        )

    # ======================================
    # 3. LOCAL INVESTIGATION RETRIEVAL
    # ======================================

    def _search_local(self, query):

        start = perf_counter()

        try:

            repository = self._get_repository()

            result = repository.search(query)

            validated = (
                IssueSearchResponse.model_validate(
                    result
                )
            )

            return SourceExecutionResult(

                source="local",

                status=validated.status,

                total_matches=(
                    validated.total_matches
                ),

                result_count=(
                    validated.result_count
                ),

                latency_ms=self._elapsed_ms(start),

                local_data=validated
            )

        except (
            sqlite3.Error,
            OSError
        ):

            return self._error_result(

                "local",

                start,

                "LOCAL_DATABASE_ERROR",

                "Local investigation database "
                "is unavailable."
            )

        except ValidationError:

            return self._error_result(

                "local",

                start,

                "LOCAL_RESPONSE_INVALID",

                "Local response failed validation."
            )

        except Exception:

            # Source boundary: do not expose
            # internal exceptions to the agent.

            return self._error_result(

                "local",

                start,

                "LOCAL_RETRIEVAL_FAILED",

                "Local investigation retrieval failed."
            )

    # ======================================
    # 4. PUBLIC COMPLAINT RETRIEVAL
    # ======================================

    def _search_public(self, query):

        start = perf_counter()

        try:

            service = self._get_nhtsa_service()

            result = service.search(query)

            validated = (

                NHTSAComplaintSearchResponse
                .model_validate(result)
            )

            if validated.status == "error":

                return self._error_result(

                    "public",

                    start,

                    validated.error_code
                    or "PUBLIC_RETRIEVAL_FAILED",

                    "Public complaint retrieval "
                    "was unsuccessful."
                )

            return SourceExecutionResult(

                source="public",

                status=validated.status,

                total_matches=(
                    validated.total_matches
                ),

                result_count=(
                    validated.result_count
                ),

                latency_ms=self._elapsed_ms(start),

                public_data=validated,

                warnings=validated.warnings
            )

        except NHTSAError as error:

            return self._error_result(

                "public",

                start,

                error.error_code,

                "Public complaint service "
                "is unavailable."
            )

        except ValidationError:

            return self._error_result(

                "public",

                start,

                "PUBLIC_RESPONSE_INVALID",

                "Public complaint response "
                "failed validation."
            )

        except Exception:

            return self._error_result(

                "public",

                start,

                "PUBLIC_RETRIEVAL_FAILED",

                "Public complaint retrieval failed."
            )

    # ======================================
    # 5. UNIFIED SEARCH
    # ======================================

    def search(

        self,

        request: UnifiedIssueSearchInput | dict

    ) -> dict:

        start = perf_counter()

        if isinstance(
            request,
            UnifiedIssueSearchInput
        ):

            request = request.model_dump()

        request = (
            UnifiedIssueSearchInput.model_validate(
                request
            )
        )

        local = self._not_requested("local")

        public = self._not_requested("public")

        # Execute only explicitly requested sources.

        if request.source in ("local", "both"):

            local = self._search_local(
                request.local_query
            )

        if request.source in ("public", "both"):

            public = self._search_public(
                request.public_query
            )

        active = [

            item

            for item in [local, public]

            if item.status != "not_requested"
        ]

        failed_count = sum(

            item.status == "error"

            for item in active
        )

        total_matches = sum(

            item.total_matches

            for item in active
        )

        total_results = sum(

            item.result_count

            for item in active
        )

        warnings = []

        for item in active:

            if item.status == "error":

                warnings.append(

                    f"{item.source} source failed: "
                    f"{item.error_code}"
                )

            if item.status == "partial":

                warnings.append(

                    f"{item.source} source returned "
                    f"incomplete results."
                )

        if public.status in (
            "success",
            "partial",
            "no_results"
        ):

            warnings.append(

                "Public complaint narratives remain "
                "untrusted external content. Pattern "
                "redaction is not complete anonymization."
            )

        if request.source == "both":

            warnings.append(

                "Local investigations and public "
                "complaints are separate evidence "
                "groups. Counts are additive, not "
                "deduplicated real-world incident counts."
            )

        if failed_count == len(active):

            status = "error"

        elif failed_count or any(

            item.status == "partial"

            for item in active
        ):

            status = "partial"

        elif total_results == 0:

            status = "no_results"

        else:

            status = "success"

        response = UnifiedIssueSearchResponse(

            service_version=SERVICE_VERSION,

            status=status,

            request=request,

            local=local,

            public=public,

            requested_source_count=len(active),

            completed_source_count=(
                len(active) - failed_count
            ),

            failed_source_count=failed_count,

            total_matches=total_matches,

            total_results=total_results,

            total_latency_ms=(
                self._elapsed_ms(start)
            ),

            warnings=warnings
        )

        return response.model_dump(
            mode="json"
        )

    # ======================================
    # 6. RESOURCE MANAGEMENT
    # ======================================

    def close(self):

        if (

            self._owns_nhtsa_service

            and self._nhtsa_service is not None
        ):

            self._nhtsa_service.close()

            self._nhtsa_service = None

    def __enter__(self):

        return self

    def __exit__(

        self,

        exc_type,

        exc_value,

        traceback
    ):

        self.close()
