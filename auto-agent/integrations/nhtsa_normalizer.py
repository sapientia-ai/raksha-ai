
"""
Normalize validated NHTSA complaints.

Preserves provenance and uncertainty.
Applies pattern-based narrative redaction.
"""

from collections import Counter
from datetime import datetime, date
from urllib.parse import urlparse

from pydantic import ValidationError

from integrations.nhtsa_schemas import (
    NHTSARawComplaint,
    NormalizedComplaint,
    NormalizedVehicle
)

from integrations.nhtsa_client import (
    NHTSAFetchResult
)

from integrations.nhtsa_config import (
    NHTSA_API_URL
)

from integrations.pii_redactor import (
    PIIRedactor
)


NORMALIZER_VERSION = "1.0.0"


def parse_date(value, field_name, warnings):

    if not value:

        return None

    for date_format in [

        "%m/%d/%Y",

        "%Y-%m-%d"
    ]:

        try:

            return datetime.strptime(
                value,
                date_format
            ).date()

        except ValueError:

            continue

    warnings.append(
        f"Invalid date in {field_name}."
    )

    return None


def parse_model_year(value, warnings):

    if value is None or value == "":

        return None

    if isinstance(value, bool):

        warnings.append(
            "Invalid product model year."
        )

        return None

    if not str(value).isdigit():

        warnings.append(
            "Invalid product model year."
        )

        return None

    year = int(value)

    if not 1900 <= year <= date.today().year + 1:

        warnings.append(
            "Product model year outside valid range."
        )

        return None

    return year


class NHTSANormalizer:

    def __init__(self):

        self.redactor = PIIRedactor()

    @staticmethod
    def validate_source_url(url):

        parsed = urlparse(url)

        approved = urlparse(NHTSA_API_URL)

        if (

            parsed.scheme != approved.scheme

            or parsed.netloc != approved.netloc

            or parsed.path != approved.path

            or parsed.fragment
        ):

            raise ValueError(
                "Invalid complaint source URL."
            )

    def normalize_complaint(

        self,

        complaint: NHTSARawComplaint,

        source_url: str,

        retrieved_at: datetime

    ) -> tuple[NormalizedComplaint, dict]:

        self.validate_source_url(source_url)

        warnings = []

        redaction_counts = Counter()

        def redact_text(value):

            result = self.redactor.redact(value)

            redaction_counts.update(
                result["redaction_types"]
            )

            return result["text"]

        vehicles = []

        for product in complaint.products:

            # Do not treat non-vehicle products
            # as vehicle records.

            if (

                product.type

                and product.type.casefold() != "vehicle"
            ):

                warnings.append(
                    "Non-vehicle product excluded."
                )

                continue

            vehicle = NormalizedVehicle(

                manufacturer=redact_text(
                    product.manufacturer
                ),

                make=redact_text(
                    product.productMake
                ),

                model=redact_text(
                    product.productModel
                ),

                model_year=parse_model_year(
                    product.productYear,
                    warnings
                ),

                product_type=redact_text(
                    product.type
                )
            )

            vehicles.append(vehicle)

        if not vehicles:

            warnings.append(
                "Vehicle product details unavailable."
            )

        normalized = NormalizedComplaint(

            complaint_id=(
                f"NHTSA-{complaint.odiNumber}"
            ),

            odi_number=complaint.odiNumber,

            manufacturer=redact_text(
                complaint.manufacturer
            ),

            vehicles=vehicles,

            components_raw=redact_text(
                complaint.components
            ),

            summary=redact_text(
                complaint.summary
            ),

            incident_date=parse_date(

                complaint.dateOfIncident,

                "dateOfIncident",

                warnings
            ),

            complaint_filed_date=parse_date(

                complaint.dateComplaintFiled,

                "dateComplaintFiled",

                warnings
            ),

            crash_reported=complaint.crash,

            fire_reported=complaint.fire,

            injuries_reported=(
                complaint.numberOfInjuries
            ),

            deaths_reported=(
                complaint.numberOfDeaths
            ),

            source_url=source_url,

            retrieved_at=retrieved_at,

            redaction_status=(
                "pattern_redaction_applied"
            ),

            normalization_warnings=warnings
        )

        statistics = {

            "redaction_count": sum(
                redaction_counts.values()
            ),

            "redaction_types": dict(
                redaction_counts
            ),

            "warning_count": len(warnings)
        }

        return normalized, statistics

    def normalize_batch(

        self,

        fetch_result: NHTSAFetchResult

    ) -> dict:

        normalized_records = []

        invalid_count = 0

        warning_count = 0

        records_with_redaction = 0

        total_redactions = Counter()

        for complaint in fetch_result.records:

            try:

                record, statistics = (
                    self.normalize_complaint(

                        complaint,

                        fetch_result.request_url,

                        fetch_result.retrieved_at
                    )
                )

            except (
                ValidationError,
                ValueError,
                TypeError
            ):

                invalid_count += 1

                continue

            normalized_records.append(record)

            warning_count += (
                statistics["warning_count"]
            )

            if statistics["redaction_count"]:

                records_with_redaction += 1

            total_redactions.update(
                statistics["redaction_types"]
            )

        return {

            "normalizer_version": NORMALIZER_VERSION,

            "records": normalized_records,

            "input_record_count": len(
                fetch_result.records
            ),

            "normalized_record_count": len(
                normalized_records
            ),

            "normalization_failure_count": (
                invalid_count
            ),

            "normalization_warning_count": (
                warning_count
            ),

            "records_with_redaction": (
                records_with_redaction
            ),

            "total_redactions": sum(
                total_redactions.values()
            ),

            "redaction_types": dict(
                total_redactions
            )
        }
