
"""
Reusable NHTSA public complaint API client.

Responsibilities:
- Validate request arguments
- Restrict external endpoint
- Reuse HTTP connections
- Apply bounded retries
- Validate response envelope
- Validate individual complaint records
- Remove duplicate ODI identifiers
- Preserve execution metadata

Narrative redaction and complaint normalization
are handled by a separate downstream component.
"""

import json
import hashlib

from dataclasses import dataclass, field
from datetime import datetime, timezone
from time import perf_counter, sleep
from urllib.parse import urlparse
from email.utils import parsedate_to_datetime

import truststore

truststore.inject_into_ssl()

import requests

from requests.adapters import HTTPAdapter
from pydantic import ValidationError

from integrations.nhtsa_config import (
    NHTSA_API_URL,
    NHTSA_ALLOWED_HOST,
    CONNECT_TIMEOUT,
    READ_TIMEOUT,
    MAX_ATTEMPTS,
    BACKOFF_FACTOR,
    MAX_RETRY_DELAY,
    MAX_RESPONSE_BYTES,
    RETRYABLE_HTTP_STATUS,
    USER_AGENT
)

from integrations.nhtsa_schemas import (
    NHTSAComplaintSearchInput,
    NHTSARawComplaint
)

from integrations.nhtsa_exceptions import (
    NHTSAError,
    NHTSAConnectionError,
    NHTSAHTTPError,
    NHTSAResponseError,
    NHTSASecurityError
)


CLIENT_VERSION = "1.0.0"


# ==========================================
# 1. INTERNAL FETCH RESULT
# ==========================================

@dataclass
class NHTSAFetchResult:

    request: NHTSAComplaintSearchInput

    records: list[NHTSARawComplaint] = field(
        repr=False
    )

    api_record_count: int

    valid_record_count: int

    invalid_record_count: int

    duplicate_record_count: int

    request_url: str

    retrieved_at: datetime

    response_size_bytes: int

    response_sha256: str

    http_status: int

    attempt_count: int

    api_latency_ms: float

    total_latency_ms: float

    warnings: list[str] = field(
        default_factory=list
    )

    def metadata(self) -> dict:

        # Raw complaint narratives are
        # intentionally excluded.

        return {

            "client_version": CLIENT_VERSION,

            "vehicle": self.request.to_api_params(),

            "api_record_count": self.api_record_count,

            "valid_record_count": self.valid_record_count,

            "invalid_record_count": self.invalid_record_count,

            "duplicate_record_count": self.duplicate_record_count,

            "request_url": self.request_url,

            "retrieved_at": self.retrieved_at.isoformat(),

            "response_size_bytes": self.response_size_bytes,

            "response_sha256": self.response_sha256,

            "http_status": self.http_status,

            "attempt_count": self.attempt_count,

            "api_latency_ms": self.api_latency_ms,

            "total_latency_ms": self.total_latency_ms,

            "warnings": self.warnings
        }


# ==========================================
# 2. NHTSA CLIENT
# ==========================================

class NHTSAClient:

    def __init__(self):

        self.api_url = NHTSA_API_URL

        self._validate_endpoint(
            self.api_url
        )

        self.session = requests.Session()

        self.session.headers.update({

            "Accept": "application/json",

            "User-Agent": USER_AGENT
        })

        # Retries are handled explicitly below.
        # Disable adapter-level retries to avoid
        # accidentally multiplying retry attempts.

        adapter = HTTPAdapter(

            max_retries=0,

            pool_connections=2,

            pool_maxsize=4
        )

        self.session.mount(
            "https://",
            adapter
        )


    # ======================================
    # 3. ENDPOINT VALIDATION
    # ======================================

    @staticmethod
    def _validate_endpoint(url):

        if url != NHTSA_API_URL:

            raise NHTSASecurityError(

                "External endpoint is not approved.",

                error_code="UNAPPROVED_ENDPOINT"
            )

        parsed = urlparse(url)

        if (

            parsed.scheme != "https"

            or parsed.hostname != NHTSA_ALLOWED_HOST

            or parsed.username is not None

            or parsed.password is not None

            or parsed.port not in (None, 443)

            or parsed.query

            or parsed.fragment
        ):

            raise NHTSASecurityError(

                "External endpoint failed validation.",

                error_code="UNAPPROVED_ENDPOINT"
            )


    # ======================================
    # 4. RETRY DELAY
    # ======================================

    @staticmethod
    def _retry_delay(attempt, retry_after=None):

        delay = min(

            BACKOFF_FACTOR * (2 ** (attempt - 1)),

            MAX_RETRY_DELAY
        )

        if retry_after:

            try:

                requested_delay = float(
                    retry_after
                )

            except ValueError:

                try:

                    retry_date = parsedate_to_datetime(
                        retry_after
                    )

                    requested_delay = (

                        retry_date
                        - datetime.now(timezone.utc)

                    ).total_seconds()

                except (
                    ValueError,
                    TypeError,
                    OverflowError
                ):

                    return delay

            if requested_delay > MAX_RETRY_DELAY:

                # Do not retry earlier than the
                # server requested. Stop instead.

                return None

            delay = max(
                delay,
                requested_delay
            )

        return delay


    # ======================================
    # 5. READ AND VALIDATE HTTP RESPONSE
    # ======================================

    @staticmethod
    def _read_response(response):

        content_type = response.headers.get(
            "Content-Type",
            ""
        )

        media_type = (
            content_type.split(";")[0]
            .strip()
            .lower()
        )

        if media_type != "application/json":

            raise NHTSAResponseError(

                "Expected a JSON response.",

                error_code="UNEXPECTED_CONTENT_TYPE"
            )

        content = bytearray()

        for chunk in response.iter_content(
            chunk_size=65536
        ):

            content.extend(chunk)

            if len(content) > MAX_RESPONSE_BYTES:

                raise NHTSAResponseError(

                    "External response exceeds size limit.",

                    error_code="RESPONSE_TOO_LARGE"
                )

        try:

            payload = json.loads(content)

        except (
            json.JSONDecodeError,
            UnicodeDecodeError
        ):

            raise NHTSAResponseError(

                "External response contains invalid JSON.",

                error_code="INVALID_JSON"
            ) from None

        return payload, {

            "response_size_bytes": len(content),

            "response_sha256": hashlib.sha256(
                content
            ).hexdigest()
        }


    # ======================================
    # 6. SINGLE HTTP REQUEST
    # ======================================

    def _request_once(self, request):

        self._validate_endpoint(
            self.api_url
        )

        start = perf_counter()

        with self.session.get(

            self.api_url,

            params=request.to_api_params(),

            timeout=(
                CONNECT_TIMEOUT,
                READ_TIMEOUT
            ),

            verify=True,

            allow_redirects=False,

            stream=True

        ) as response:

            if response.status_code != 200:

                error = NHTSAHTTPError(

                    f"NHTSA returned HTTP "
                    f"{response.status_code}.",

                    error_code="HTTP_ERROR",

                    retryable=(
                        response.status_code
                        in RETRYABLE_HTTP_STATUS
                    ),

                    http_status=response.status_code
                )

                error.retry_after = (
                    response.headers.get("Retry-After")
                )

                raise error

            payload, metadata = (
                self._read_response(response)
            )

            metadata.update({

                "request_url": response.url,

                "http_status": response.status_code,

                "api_latency_ms": round(

                    (perf_counter() - start) * 1000,

                    3
                )
            })

        return payload, metadata


    # ======================================
    # 7. REQUEST WITH BOUNDED RETRIES
    # ======================================

    def _request_with_retry(self, request):

        for attempt in range(
            1,
            MAX_ATTEMPTS + 1
        ):

            try:

                payload, metadata = (
                    self._request_once(request)
                )

                metadata["attempt_count"] = attempt

                return payload, metadata

            except requests.exceptions.SSLError:

                raise NHTSASecurityError(

                    "TLS certificate verification failed.",

                    error_code="TLS_ERROR"

                ) from None

            except requests.exceptions.Timeout:

                error = NHTSAConnectionError(

                    "NHTSA request timed out.",

                    error_code="REQUEST_TIMEOUT",

                    retryable=True
                )

            except requests.exceptions.ConnectionError:

                error = NHTSAConnectionError(

                    "Unable to connect to NHTSA.",

                    error_code="CONNECTION_ERROR",

                    retryable=True
                )

            except NHTSAError as exc:

                error = exc

            except requests.RequestException:

                raise NHTSAConnectionError(

                    "External HTTP request failed.",

                    error_code="REQUEST_FAILED"

                ) from None

            if (

                not error.retryable

                or attempt >= MAX_ATTEMPTS
            ):

                raise error from None

            delay = self._retry_delay(

                attempt,

                getattr(
                    error,
                    "retry_after",
                    None
                )
            )

            if delay is None:

                raise error from None

            sleep(delay)


    # ======================================
    # 8. RESPONSE ENVELOPE VALIDATION
    # ======================================

    @staticmethod
    def _validate_envelope(payload):

        if not isinstance(payload, dict):

            raise NHTSAResponseError(

                "Expected a JSON object.",

                error_code="INVALID_RESPONSE"
            )

        count = payload.get("count")

        records = payload.get("results")

        if (

            type(count) is not int

            or count < 0

            or not isinstance(records, list)
        ):

            raise NHTSAResponseError(

                "Invalid API response envelope.",

                error_code="INVALID_RESPONSE"
            )

        if count != len(records):

            raise NHTSAResponseError(

                "Reported count differs from actual records.",

                error_code="COUNT_MISMATCH"
            )

        return records


    # ======================================
    # 9. RECORD-LEVEL VALIDATION
    # ======================================

    @staticmethod
    def _validate_records(raw_records):

        valid_records = []

        seen_records = {}

        invalid_count = 0

        duplicate_count = 0

        warnings = []

        conflicting_duplicates = 0

        for record in raw_records:

            try:

                complaint = (
                    NHTSARawComplaint.model_validate(
                        record
                    )
                )

            except ValidationError:

                # Do not log raw validation errors.
                # They may contain personal data.

                invalid_count += 1

                continue

            odi = complaint.odiNumber

            if odi in seen_records:

                duplicate_count += 1

                if complaint != seen_records[odi]:

                    conflicting_duplicates += 1

                continue

            seen_records[odi] = complaint

            valid_records.append(complaint)

        if invalid_count:

            warnings.append(

                f"{invalid_count} invalid complaint "
                f"records were excluded."
            )

        if duplicate_count:

            warnings.append(

                f"{duplicate_count} repeated ODI "
                f"records were excluded."
            )

        if conflicting_duplicates:

            warnings.append(

                f"{conflicting_duplicates} repeated "
                f"ODI records contained differing data. "
                f"First valid record retained; review required."
            )

        if raw_records and not valid_records:

            raise NHTSAResponseError(

                "No valid complaint records remained.",

                error_code="ALL_RECORDS_INVALID"
            )

        return (

            valid_records,

            invalid_count,

            duplicate_count,

            warnings
        )


    # ======================================
    # 10. PUBLIC FETCH METHOD
    # ======================================

    def fetch_complaints(

        self,

        request: NHTSAComplaintSearchInput | dict

    ) -> NHTSAFetchResult:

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

        payload, metadata = (
            self._request_with_retry(request)
        )

        raw_records = (
            self._validate_envelope(payload)
        )

        (
            records,
            invalid_count,
            duplicate_count,
            warnings

        ) = self._validate_records(raw_records)

        return NHTSAFetchResult(

            request=request,

            records=records,

            api_record_count=len(raw_records),

            valid_record_count=len(records),

            invalid_record_count=invalid_count,

            duplicate_record_count=duplicate_count,

            request_url=metadata["request_url"],

            retrieved_at=datetime.now(timezone.utc),

            response_size_bytes=(
                metadata["response_size_bytes"]
            ),

            response_sha256=(
                metadata["response_sha256"]
            ),

            http_status=metadata["http_status"],

            attempt_count=metadata["attempt_count"],

            api_latency_ms=metadata["api_latency_ms"],

            total_latency_ms=round(

                (perf_counter() - start) * 1000,

                3
            ),

            warnings=warnings
        )


    # ======================================
    # 11. RESOURCE MANAGEMENT
    # ======================================

    def close(self):

        self.session.close()

    def __enter__(self):

        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback
    ):

        self.close()
