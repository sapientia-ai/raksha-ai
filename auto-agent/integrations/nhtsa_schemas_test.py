
"""
Unit tests for NHTSA request and response schemas.

All records in this test file are fictional.
No live API requests are performed.
"""

import unittest

from datetime import datetime, timezone

from pydantic import ValidationError

from integrations.nhtsa_schemas import (
    NHTSAComplaintSearchInput,
    NHTSARawComplaint,
    NHTSARawProduct,
    NHTSAAPIResponse,
    NormalizedComplaint,
    NHTSAComplaintSearchResponse
)


def sample_complaint():

    return {

        "odiNumber": 12345678,

        "manufacturer": "Example Manufacturer",

        "components": "SERVICE BRAKES, HYDRAULIC",

        "summary": "Fictional braking complaint.",

        "dateOfIncident": "01/15/2025",

        "dateComplaintFiled": "01/20/2025",

        "crash": False,

        "fire": False,

        "numberOfInjuries": 0,

        "numberOfDeaths": 0,

        "vin": "FICTIONAL_TEST_VIN",

        "products": [

            {
                "manufacturer": "Example Manufacturer",
                "productMake": "NISSAN",
                "productModel": "ROGUE",
                "productYear": "2019",
                "type": "Vehicle"
            }
        ]
    }


def sample_request():

    return NHTSAComplaintSearchInput(

        make="Nissan",

        model="Rogue",

        model_year=2019
    )


def sample_normalized():

    return {

        "complaint_id": "NHTSA-12345678",

        "odi_number": 12345678,

        "vehicles": [],

        "components_raw": "SERVICE BRAKES, HYDRAULIC",

        "summary": "Fictional complaint.",

        "incident_date": "2025-01-15",

        "complaint_filed_date": "2025-01-20",

        "source_url": (
            "https://api.nhtsa.gov"
            "/complaints/complaintsByVehicle"
        ),

        "retrieved_at": datetime.now(timezone.utc)
    }


def sample_search_response():

    return {

        "status": "success",

        "request": sample_request(),

        "api_record_count": 1,

        "normalized_record_count": 1,

        "invalid_record_count": 0,

        "duplicate_record_count": 0,

        "total_matches": 1,

        "result_count": 1,

        "has_more": False,

        "api_latency_ms": 100.0,

        "total_latency_ms": 101.0,

        "results": [sample_normalized()]
    }


class TestNHTSASchemas(unittest.TestCase):

    def test_01_valid_request(self):

        request = sample_request()

        self.assertEqual(request.make, "Nissan")

        self.assertEqual(request.model_year, 2019)

        self.assertEqual(request.limit, 10)


    def test_02_api_parameter_mapping(self):

        request = NHTSAComplaintSearchInput(

            make="Nissan",

            model="Rogue",

            model_year=2019,

            component="SERVICE BRAKES",

            keyword="braking"
        )

        self.assertEqual(

            request.to_api_params(),

            {
                "make": "Nissan",
                "model": "Rogue",
                "modelYear": 2019
            }
        )


    def test_03_empty_make_rejected(self):

        with self.assertRaises(ValidationError):

            NHTSAComplaintSearchInput(

                make=" ",

                model="Rogue",

                model_year=2019
            )


    def test_04_invalid_year_rejected(self):

        for year in [1800, 2101, "2019"]:

            with self.subTest(year=year):

                with self.assertRaises(ValidationError):

                    NHTSAComplaintSearchInput(

                        make="Nissan",

                        model="Rogue",

                        model_year=year
                    )


    def test_05_invalid_limit_rejected(self):

        for limit in [0, 51, -1, "10"]:

            with self.subTest(limit=limit):

                with self.assertRaises(ValidationError):

                    NHTSAComplaintSearchInput(

                        make="Nissan",

                        model="Rogue",

                        model_year=2019,

                        limit=limit
                    )


    def test_06_unknown_request_field_rejected(self):

        with self.assertRaises(ValidationError):

            NHTSAComplaintSearchInput(

                make="Nissan",

                model="Rogue",

                model_year=2019,

                url="https://example.com"
            )


    def test_07_invalid_vehicle_identifier(self):

        with self.assertRaises(ValidationError):

            NHTSAComplaintSearchInput(

                make="Nissan?url=example",

                model="Rogue",

                model_year=2019
            )


    def test_08_control_character_rejected(self):

        with self.assertRaises(ValidationError):

            NHTSAComplaintSearchInput(

                make="Nissan",

                model="Rogue",

                model_year=2019,

                keyword="brake\x00failure"
            )


    def test_09_valid_raw_complaint(self):

        complaint = NHTSARawComplaint.model_validate(
            sample_complaint()
        )

        self.assertEqual(
            complaint.odiNumber,
            12345678
        )

        self.assertFalse(complaint.crash)


    def test_10_nested_product_fields(self):

        complaint = NHTSARawComplaint.model_validate(
            sample_complaint()
        )

        product = complaint.products[0]

        self.assertIsInstance(
            product,
            NHTSARawProduct
        )

        self.assertEqual(
            product.productMake,
            "NISSAN"
        )

        self.assertEqual(
            product.productModel,
            "ROGUE"
        )


    def test_11_vin_excluded(self):

        complaint = NHTSARawComplaint.model_validate(
            sample_complaint()
        )

        serialized = complaint.model_dump()

        self.assertNotIn("vin", serialized)


    def test_12_external_extra_field_ignored(self):

        payload = sample_complaint()

        payload["future_api_field"] = "example"

        complaint = NHTSARawComplaint.model_validate(
            payload
        )

        self.assertNotIn(

            "future_api_field",

            complaint.model_dump()
        )


    def test_13_missing_optional_values(self):

        complaint = NHTSARawComplaint(
            odiNumber=12345678
        )

        self.assertIsNone(complaint.crash)

        self.assertIsNone(complaint.fire)

        self.assertIsNone(
            complaint.numberOfInjuries
        )


    def test_14_invalid_odi_rejected(self):

        for odi in [0, -1, "12345678"]:

            with self.subTest(odi=odi):

                with self.assertRaises(ValidationError):

                    NHTSARawComplaint(
                        odiNumber=odi
                    )


    def test_15_negative_injuries_rejected(self):

        payload = sample_complaint()

        payload["numberOfInjuries"] = -1

        with self.assertRaises(ValidationError):

            NHTSARawComplaint.model_validate(
                payload
            )


    def test_16_invalid_boolean_rejected(self):

        payload = sample_complaint()

        payload["crash"] = "yes"

        with self.assertRaises(ValidationError):

            NHTSARawComplaint.model_validate(
                payload
            )


    def test_17_valid_api_response(self):

        response = NHTSAAPIResponse(

            count=1,

            message="Results returned",

            results=[sample_complaint()]
        )

        self.assertEqual(
            len(response.results),
            1
        )


    def test_18_count_mismatch_rejected(self):

        with self.assertRaises(ValidationError):

            NHTSAAPIResponse(

                count=2,

                results=[sample_complaint()]
            )


    def test_19_empty_api_response(self):

        response = NHTSAAPIResponse(

            count=0,

            results=[]
        )

        self.assertEqual(response.results, [])


    def test_20_component_string_preserved(self):

        complaint = NHTSARawComplaint.model_validate(
            sample_complaint()
        )

        self.assertEqual(

            complaint.components,

            "SERVICE BRAKES, HYDRAULIC"
        )


    def test_21_normalized_complaint(self):

        complaint = NormalizedComplaint.model_validate(
            sample_normalized()
        )

        self.assertEqual(
            complaint.source,
            "NHTSA"
        )

        self.assertEqual(
            complaint.root_cause_status,
            "unknown"
        )

        self.assertEqual(

            complaint.incident_date.isoformat(),

            "2025-01-15"
        )


    def test_22_complaint_identity_mismatch(self):

        payload = sample_normalized()

        payload["complaint_id"] = "NHTSA-999999"

        with self.assertRaises(ValidationError):

            NormalizedComplaint.model_validate(
                payload
            )


    def test_23_verified_root_cause_rejected(self):

        payload = sample_normalized()

        payload["root_cause_status"] = "confirmed"

        with self.assertRaises(ValidationError):

            NormalizedComplaint.model_validate(
                payload
            )


    def test_24_valid_search_response(self):

        response = (
            NHTSAComplaintSearchResponse.model_validate(
                sample_search_response()
            )
        )

        self.assertEqual(response.result_count, 1)

        self.assertEqual(response.status, "success")


    def test_25_invalid_search_result_count(self):

        payload = sample_search_response()

        payload["result_count"] = 2

        with self.assertRaises(ValidationError):

            NHTSAComplaintSearchResponse.model_validate(
                payload
            )


    def test_26_error_requires_details(self):

        payload = sample_search_response()

        payload.update({

            "status": "error",

            "result_count": 0,

            "results": []
        })

        with self.assertRaises(ValidationError):

            NHTSAComplaintSearchResponse.model_validate(
                payload
            )


    def test_27_invalid_pagination(self):

        payload = sample_search_response()

        payload["has_more"] = True

        with self.assertRaises(ValidationError):

            NHTSAComplaintSearchResponse.model_validate(
                payload
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
