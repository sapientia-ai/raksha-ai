
"""
Application service for NHTSA complaint search.

Coordinates fetch, normalization, filtering,
pagination and structured response validation.
"""

from time import perf_counter

from integrations.nhtsa_client import (
    NHTSAClient
)

from integrations.nhtsa_normalizer import (
    NHTSANormalizer
)

from integrations.nhtsa_filter import (
    NHTSAComplaintFilter
)

from integrations.nhtsa_exceptions import (
    NHTSAError
)

from integrations.nhtsa_schemas import (
    NHTSAComplaintSearchInput,
    NHTSAComplaintSearchResponse
)


SERVICE_VERSION = "1.0.0"


class NHTSAComplaintService:

    def __init__(self, client=None):

        self.client = (
            client
            if client is not None
            else NHTSAClient()
        )

        self.normalizer = NHTSANormalizer()

        self.complaint_filter = (
            NHTSAComplaintFilter()
        )

    def search(self, request):

        return self.search_internal(
            request
        )["response"]

    def search_internal(self, request):

        start = perf_counter()

        if isinstance(
            request,
            NHTSAComplaintSearchInput
        ):

            request = request.model_dump()

        request = (
            NHTSAComplaintSearchInput.model_validate(
                request
            )
        )

        try:

            fetch_result = (
                self.client.fetch_complaints(
                    request
                )
            )

        except NHTSAError as error:

            response = NHTSAComplaintSearchResponse(

                status="error",

                request=request,

                api_record_count=0,

                normalized_record_count=0,

                invalid_record_count=0,

                duplicate_record_count=0,

                total_matches=0,

                result_count=0,

                has_more=False,

                total_latency_ms=round(

                    (perf_counter() - start) * 1000,

                    3
                ),

                results=[],

                error_code=error.error_code,

                error_message=str(error)
            )

            return {

                "service_version": SERVICE_VERSION,

                "response": response.model_dump(
                    mode="json"
                ),

                "diagnostics": {}
            }

        normalization_start = perf_counter()

        normalized = (
            self.normalizer.normalize_batch(
                fetch_result
            )
        )

        normalization_ms = (

            perf_counter() - normalization_start

        ) * 1000

        filtering_start = perf_counter()

        filtered = (
            self.complaint_filter.filter_records(

                normalized["records"],

                request
            )
        )

        filtering_ms = (

            perf_counter() - filtering_start

        ) * 1000

        warnings = list(
            fetch_result.warnings
        )

        normalization_failures = (
            normalized["normalization_failure_count"]
        )

        if normalization_failures:

            warnings.append(

                f"{normalization_failures} records "
                f"failed normalization."
            )

        if normalized["normalization_warning_count"]:

            warnings.append(

                f'{normalized["normalization_warning_count"]} '
                f'normalization warnings recorded.'
            )

        if filtered["vehicle_mismatch_count"]:

            warnings.append(

                f'{filtered["vehicle_mismatch_count"]} '
                f'records excluded because vehicle '
                f'identity could not be verified.'
            )

        warnings.append(

            "Pattern-based redaction is not "
            "guaranteed anonymization."
        )

        incomplete_processing = (

            fetch_result.invalid_record_count > 0

            or fetch_result.duplicate_record_count > 0

            or normalization_failures > 0

            or normalized["normalization_warning_count"] > 0

            or filtered["vehicle_mismatch_count"] > 0
        )

        if (

            fetch_result.valid_record_count > 0

            and normalized["normalized_record_count"] == 0
        ):

            status = "error"

            error_code = "NORMALIZATION_FAILED"

            error_message = (
                "No complaint records could be normalized."
            )

        elif incomplete_processing:

            status = "partial"

            error_code = None

            error_message = None

        elif not filtered["records"]:

            status = "no_results"

            error_code = None

            error_message = None

        else:

            status = "success"

            error_code = None

            error_message = None

        response = NHTSAComplaintSearchResponse(

            status=status,

            request=request,

            api_record_count=(
                fetch_result.api_record_count
            ),

            normalized_record_count=(
                normalized["normalized_record_count"]
            ),

            invalid_record_count=(

                fetch_result.invalid_record_count

                + normalization_failures
            ),

            duplicate_record_count=(
                fetch_result.duplicate_record_count
            ),

            total_matches=(
                filtered["total_matches"]
            ),

            result_count=(
                filtered["result_count"]
            ),

            has_more=filtered["has_more"],

            api_latency_ms=(
                fetch_result.api_latency_ms
            ),

            total_latency_ms=round(

                (perf_counter() - start) * 1000,

                3
            ),

            results=filtered["records"],

            warnings=warnings,

            error_code=error_code,

            error_message=error_message
        )

        diagnostics = {

            "fetch_metadata": (
                fetch_result.metadata()
            ),

            "normalization_statistics": {

                key: value

                for key, value in normalized.items()

                if key != "records"
            },

            "filter_statistics": {

                key: value

                for key, value in filtered.items()

                if key != "records"
            },

            "normalization_ms": round(
                normalization_ms,
                3
            ),

            "filtering_ms": round(
                filtering_ms,
                3
            )
        }

        return {

            "service_version": SERVICE_VERSION,

            "response": response.model_dump(
                mode="json"
            ),

            "diagnostics": diagnostics
        }

    def close(self):

        self.client.close()

    def __enter__(self):

        return self

    def __exit__(

        self,

        exc_type,

        exc_value,

        traceback
    ):

        self.close()
