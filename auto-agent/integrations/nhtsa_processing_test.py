
"""
Offline tests for NHTSA processing pipeline.
All complaint records are fictional.
"""

import unittest

from datetime import datetime, timezone
from unittest.mock import MagicMock

from integrations.pii_redactor import (
    PIIRedactor
)

from integrations.nhtsa_normalizer import (
    NHTSANormalizer,
    parse_date,
    parse_model_year
)

from integrations.automotive_component_mapper import (
    resolve_component,
    contains_phrase
)

from integrations.nhtsa_filter import (
    NHTSAComplaintFilter
)

from integrations.nhtsa_service import (
    NHTSAComplaintService
)

from integrations.nhtsa_client import (
    NHTSAFetchResult
)

from integrations.nhtsa_exceptions import (
    NHTSAConnectionError
)

from integrations.nhtsa_schemas import (
    NHTSARawComplaint,
    NHTSAComplaintSearchInput,
    NHTSAComplaintSearchResponse
)

from integrations.nhtsa_config import (
    NHTSA_API_URL
)

from integrations.nhtsa_schemas_test import (
    sample_complaint
)


def build_request(**kwargs):

    return NHTSAComplaintSearchInput(

        **{

            "make": "Nissan",

            "model": "Rogue",

            "model_year": 2019,

            **kwargs
        }
    )


def build_raw(

    odi=12345678,

    component="FORWARD COLLISION AVOIDANCE",

    summary="Unexpected braking at 60 km/h.",

    **kwargs
):

    payload = sample_complaint()

    payload.update({

        "odiNumber": odi,

        "components": component,

        "summary": summary,

        **kwargs
    })

    return NHTSARawComplaint.model_validate(
        payload
    )


def build_fetch_result(records):

    return NHTSAFetchResult(

        request=build_request(),

        records=records,

        api_record_count=len(records),

        valid_record_count=len(records),

        invalid_record_count=0,

        duplicate_record_count=0,

        request_url=NHTSA_API_URL,

        retrieved_at=datetime.now(timezone.utc),

        response_size_bytes=1000,

        response_sha256="a" * 64,

        http_status=200,

        attempt_count=1,

        api_latency_ms=100.0,

        total_latency_ms=101.0
    )


class TestNHTSAProcessing(unittest.TestCase):

    def setUp(self):

        self.redactor = PIIRedactor()

        self.normalizer = NHTSANormalizer()

        self.filter = NHTSAComplaintFilter()

    def normalize(self, raw):

        record, _ = (
            self.normalizer.normalize_complaint(

                raw,

                NHTSA_API_URL,

                datetime.now(timezone.utc)
            )
        )

        return record

    def test_01_email_redaction(self):

        result = self.redactor.redact(
            "Contact driver@example.com"
        )

        self.assertIn(
            "[EMAIL]",
            result["text"]
        )

        self.assertNotIn(
            "driver@example.com",
            result["text"]
        )

    def test_02_phone_redaction(self):

        result = self.redactor.redact(
            "Call 202-555-0142"
        )

        self.assertIn(
            "[PHONE]",
            result["text"]
        )

    def test_03_vin_redaction(self):

        result = self.redactor.redact(
            "VIN 1ABCDEFG2HJKLM345"
        )

        self.assertIn(
            "[VIN]",
            result["text"]
        )

    def test_04_ssn_redaction(self):

        result = self.redactor.redact(
            "Identifier 000-00-0000"
        )

        self.assertIn(
            "[SSN]",
            result["text"]
        )

    def test_05_url_redaction(self):

        result = self.redactor.redact(
            "See https://example.com/report"
        )

        self.assertIn(
            "[URL]",
            result["text"]
        )

    def test_06_engineering_values_preserved(self):

        text = (
            "Braking at 60 km/h and 2.5 m/s2."
        )

        result = self.redactor.redact(text)

        self.assertEqual(
            result["text"],
            text
        )

    def test_07_missing_summary(self):

        result = self.redactor.redact(None)

        self.assertIsNone(
            result["text"]
        )

    def test_08_date_conversion(self):

        warnings = []

        result = parse_date(

            "01/15/2025",

            "incident_date",

            warnings
        )

        self.assertEqual(
            result.isoformat(),
            "2025-01-15"
        )

        self.assertEqual(warnings, [])

    def test_09_invalid_date(self):

        warnings = []

        result = parse_date(

            "99/99/2025",

            "incident_date",

            warnings
        )

        self.assertIsNone(result)

        self.assertTrue(warnings)

    def test_10_model_year_conversion(self):

        self.assertEqual(

            parse_model_year("2019", []),

            2019
        )

    def test_11_invalid_model_year(self):

        warnings = []

        self.assertIsNone(

            parse_model_year(
                "unknown",
                warnings
            )
        )

        self.assertTrue(warnings)

    def test_12_normalized_identity(self):

        record = self.normalize(
            build_raw()
        )

        self.assertEqual(

            record.complaint_id,

            "NHTSA-12345678"
        )

        self.assertEqual(

            record.vehicles[0].model_year,

            2019
        )

    def test_13_provenance_preserved(self):

        record = self.normalize(
            build_raw()
        )

        self.assertEqual(
            record.source,
            "NHTSA"
        )

        self.assertEqual(

            record.verification_status,

            "unverified_consumer_report"
        )

        self.assertEqual(
            record.root_cause_status,
            "unknown"
        )

    def test_14_component_string_preserved(self):

        record = self.normalize(

            build_raw(

                component="SERVICE BRAKES, HYDRAULIC"
            )
        )

        self.assertEqual(

            record.components_raw,

            "SERVICE BRAKES, HYDRAULIC"
        )

    def test_15_narrative_redacted(self):

        record = self.normalize(

            build_raw(

                summary="Contact driver@example.com"
            )
        )

        self.assertIn(
            "[EMAIL]",
            record.summary
        )

    def test_16_unknown_crash_preserved(self):

        record = self.normalize(

            build_raw(crash=None)
        )

        self.assertIsNone(
            record.crash_reported
        )

    def test_17_invalid_source_url(self):

        with self.assertRaises(ValueError):

            self.normalizer.normalize_complaint(

                build_raw(),

                "https://example.com",

                datetime.now(timezone.utc)
            )

    def test_18_aebs_alias(self):

        mapping = resolve_component("AEB")

        self.assertEqual(
            mapping["group"],
            "AEBS"
        )

    def test_19_abs_word_boundary(self):

        self.assertFalse(

            contains_phrase(
                "Shock absorber",
                "ABS"
            )
        )

        self.assertTrue(

            contains_phrase(
                "ABS warning",
                "ABS"
            )
        )

    def test_20_component_classification_match(self):

        record = self.normalize(
            build_raw()
        )

        result = self.filter.filter_records(

            [record],

            build_request(component="AEBS")
        )

        self.assertEqual(
            result["total_matches"],
            1
        )

    def test_21_symptom_only_match(self):

        record = self.normalize(

            build_raw(

                component="SERVICE BRAKES",

                summary="Phantom braking occurred."
            )
        )

        result = self.filter.filter_records(

            [record],

            build_request(component="AEBS")
        )

        self.assertEqual(
            result["total_matches"],
            1
        )

    def test_22_irrelevant_complaint_excluded(self):

        record = self.normalize(

            build_raw(

                component="ELECTRICAL SYSTEM",

                summary="Audio system stopped."
            )
        )

        result = self.filter.filter_records(

            [record],

            build_request(component="AEBS")
        )

        self.assertEqual(
            result["total_matches"],
            0
        )

    def test_23_keyword_filter(self):

        record = self.normalize(
            build_raw()
        )

        result = self.filter.filter_records(

            [record],

            build_request(

                component="AEBS",

                keyword="unexpected braking"
            )
        )

        self.assertEqual(
            result["total_matches"],
            1
        )

    def test_24_component_and_keyword(self):

        record = self.normalize(
            build_raw()
        )

        result = self.filter.filter_records(

            [record],

            build_request(

                component="AEBS",

                keyword="battery fire"
            )
        )

        self.assertEqual(
            result["total_matches"],
            0
        )

    def test_25_vehicle_mismatch(self):

        record = self.normalize(
            build_raw()
        )

        result = self.filter.filter_records(

            [record],

            build_request(model="Altima")
        )

        self.assertEqual(
            result["total_matches"],
            0
        )

        self.assertEqual(

            result["vehicle_mismatch_count"],

            1
        )

    def test_26_crash_filter(self):

        records = [

            self.normalize(
                build_raw(odi=1, crash=True)
            ),

            self.normalize(
                build_raw(odi=2, crash=False)
            )
        ]

        result = self.filter.filter_records(

            records,

            build_request(crash_only=True)
        )

        self.assertEqual(
            result["total_matches"],
            1
        )

    def test_27_fire_filter(self):

        records = [

            self.normalize(
                build_raw(odi=1, fire=True)
            ),

            self.normalize(
                build_raw(odi=2, fire=None)
            )
        ]

        result = self.filter.filter_records(

            records,

            build_request(fire_only=True)
        )

        self.assertEqual(
            result["total_matches"],
            1
        )

    def test_28_relevance_ranking(self):

        records = [

            self.normalize(

                build_raw(

                    odi=1,

                    component="SERVICE BRAKES",

                    summary="Phantom braking."
                )
            ),

            self.normalize(
                build_raw(odi=2)
            )
        ]

        result = self.filter.filter_records(

            records,

            build_request(component="AEBS")
        )

        self.assertEqual(

            result["records"][0].odi_number,

            2
        )

    def test_29_pagination(self):

        records = [

            self.normalize(
                build_raw(odi=i)
            )

            for i in range(1, 6)
        ]

        result = self.filter.filter_records(

            records,

            build_request(limit=2, offset=2)
        )

        self.assertEqual(
            result["total_matches"],
            5
        )

        self.assertEqual(
            result["result_count"],
            2
        )

        self.assertTrue(
            result["has_more"]
        )

    def test_30_service_success(self):

        client = MagicMock()

        client.fetch_complaints.return_value = (

            build_fetch_result([build_raw()])
        )

        service = NHTSAComplaintService(
            client=client
        )

        response = service.search(
            build_request(component="AEBS")
        )

        validated = (
            NHTSAComplaintSearchResponse.model_validate(
                response
            )
        )

        self.assertEqual(
            validated.status,
            "success"
        )

        self.assertEqual(
            validated.result_count,
            1
        )

    def test_31_service_no_results(self):

        client = MagicMock()

        client.fetch_complaints.return_value = (

            build_fetch_result([])
        )

        service = NHTSAComplaintService(
            client=client
        )

        response = service.search(
            build_request()
        )

        self.assertEqual(

            response["status"],

            "no_results"
        )

    def test_32_service_api_error(self):

        client = MagicMock()

        client.fetch_complaints.side_effect = (

            NHTSAConnectionError(

                "Connection unavailable.",

                error_code="CONNECTION_ERROR"
            )
        )

        service = NHTSAComplaintService(
            client=client
        )

        response = service.search(
            build_request()
        )

        self.assertEqual(
            response["status"],
            "error"
        )

        self.assertEqual(

            response["error_code"],

            "CONNECTION_ERROR"
        )

    def test_33_batch_redaction_statistics(self):

        fetch_result = build_fetch_result([

            build_raw(

                summary="Email driver@example.com"
            )
        ])

        result = self.normalizer.normalize_batch(
            fetch_result
        )

        self.assertEqual(

            result["records_with_redaction"],

            1
        )

        self.assertEqual(

            result["redaction_types"]["EMAIL"],

            1
        )

    def test_34_partial_service_response(self):

        client = MagicMock()

        fetch_result = build_fetch_result([

            build_raw()
        ])

        fetch_result.api_record_count = 2

        fetch_result.invalid_record_count = 1

        client.fetch_complaints.return_value = (
            fetch_result
        )

        service = NHTSAComplaintService(
            client=client
        )

        response = service.search(
            build_request()
        )

        self.assertEqual(
            response["status"],
            "partial"
        )

        self.assertEqual(
            response["result_count"],
            1
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
