
"""
Offline unit tests for NHTSA API client.
"""

import json
import unittest

from unittest.mock import MagicMock, patch

import requests

from pydantic import ValidationError

from integrations.nhtsa_client import (
    NHTSAClient
)

from integrations.nhtsa_exceptions import (
    NHTSAHTTPError,
    NHTSAConnectionError,
    NHTSAResponseError,
    NHTSASecurityError
)

from integrations.nhtsa_schemas_test import (
    sample_complaint
)


def make_response(

    payload=None,

    status=200,

    content_type="application/json",

    raw_content=None,

    retry_after=None
):

    response = MagicMock()

    response.status_code = status

    response.url = (
        "https://api.nhtsa.gov"
        "/complaints/complaintsByVehicle"
        "?make=Nissan&model=Rogue&modelYear=2019"
    )

    response.headers = {
        "Content-Type": content_type
    }

    if retry_after is not None:

        response.headers["Retry-After"] = retry_after

    content = (

        raw_content

        if raw_content is not None

        else json.dumps(payload).encode("utf-8")
    )

    response.iter_content.return_value = [
        content
    ]

    response.__enter__.return_value = response

    response.__exit__.return_value = False

    return response


def valid_payload():

    return {

        "count": 1,

        "message": "Results returned",

        "results": [sample_complaint()]
    }


class TestNHTSAClient(unittest.TestCase):

    def setUp(self):

        self.client = NHTSAClient()

        self.addCleanup(
            self.client.close
        )

        self.request = {

            "make": "Nissan",

            "model": "Rogue",

            "model_year": 2019
        }

        self.get_mock = MagicMock()

        self.client.session.get = self.get_mock

        sleep_patcher = patch(
            "integrations.nhtsa_client.sleep"
        )

        self.sleep_mock = sleep_patcher.start()

        self.addCleanup(
            sleep_patcher.stop
        )


    def test_01_successful_request(self):

        self.get_mock.return_value = (
            make_response(valid_payload())
        )

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertEqual(
            result.valid_record_count, 1
        )

        self.assertEqual(
            result.attempt_count, 1
        )

        self.assertEqual(
            result.http_status, 200
        )


    def test_02_empty_response(self):

        self.get_mock.return_value = make_response({

            "count": 0,

            "results": []
        })

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertEqual(
            result.records, []
        )


    def test_03_only_vehicle_parameters_sent(self):

        self.get_mock.return_value = (
            make_response(valid_payload())
        )

        request = {

            **self.request,

            "keyword": "unexpected braking",

            "component": "SERVICE BRAKES"
        }

        self.client.fetch_complaints(request)

        kwargs = self.get_mock.call_args.kwargs

        self.assertEqual(

            kwargs["params"],

            {
                "make": "Nissan",
                "model": "Rogue",
                "modelYear": 2019
            }
        )


    def test_04_tls_and_redirect_configuration(self):

        self.get_mock.return_value = (
            make_response(valid_payload())
        )

        self.client.fetch_complaints(
            self.request
        )

        kwargs = self.get_mock.call_args.kwargs

        self.assertTrue(kwargs["verify"])

        self.assertFalse(
            kwargs["allow_redirects"]
        )


    def test_05_invalid_request(self):

        with self.assertRaises(ValidationError):

            self.client.fetch_complaints({

                **self.request,

                "limit": 100
            })

        self.get_mock.assert_not_called()


    def test_06_retry_http_503(self):

        self.get_mock.side_effect = [

            make_response({}, status=503),

            make_response(valid_payload())
        ]

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertEqual(
            result.attempt_count, 2
        )

        self.sleep_mock.assert_called_once_with(
            1.0
        )


    def test_07_retry_http_429(self):

        self.get_mock.side_effect = [

            make_response(
                {},
                status=429,
                retry_after="2"
            ),

            make_response(valid_payload())
        ]

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertEqual(
            result.attempt_count, 2
        )

        self.sleep_mock.assert_called_once_with(
            2.0
        )


    def test_08_maximum_attempts(self):

        self.get_mock.return_value = (
            make_response({}, status=503)
        )

        with self.assertRaises(NHTSAHTTPError):

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(
            self.get_mock.call_count, 3
        )

        self.assertEqual(
            self.sleep_mock.call_count, 2
        )


    def test_09_no_retry_http_400(self):

        self.get_mock.return_value = (
            make_response({}, status=400)
        )

        with self.assertRaises(NHTSAHTTPError):

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(
            self.get_mock.call_count, 1
        )


    def test_10_no_retry_http_404(self):

        self.get_mock.return_value = (
            make_response({}, status=404)
        )

        with self.assertRaises(NHTSAHTTPError):

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(
            self.get_mock.call_count, 1
        )


    def test_11_timeout_recovery(self):

        self.get_mock.side_effect = [

            requests.exceptions.Timeout(),

            make_response(valid_payload())
        ]

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertEqual(
            result.attempt_count, 2
        )


    def test_12_connection_failure(self):

        self.get_mock.side_effect = (
            requests.exceptions.ConnectionError()
        )

        with self.assertRaises(
            NHTSAConnectionError
        ) as context:

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(

            context.exception.error_code,

            "CONNECTION_ERROR"
        )

        self.assertEqual(
            self.get_mock.call_count, 3
        )


    def test_13_tls_failure_not_retried(self):

        self.get_mock.side_effect = (
            requests.exceptions.SSLError()
        )

        with self.assertRaises(
            NHTSASecurityError
        ):

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(
            self.get_mock.call_count, 1
        )


    def test_14_invalid_json(self):

        self.get_mock.return_value = (
            make_response(
                raw_content=b"not valid JSON"
            )
        )

        with self.assertRaises(
            NHTSAResponseError
        ) as context:

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(

            context.exception.error_code,

            "INVALID_JSON"
        )


    def test_15_invalid_content_type(self):

        self.get_mock.return_value = (
            make_response(
                {},
                content_type="text/html"
            )
        )

        with self.assertRaises(
            NHTSAResponseError
        ):

            self.client.fetch_complaints(
                self.request
            )


    def test_16_invalid_response_envelope(self):

        self.get_mock.return_value = (
            make_response({"unexpected": []})
        )

        with self.assertRaises(
            NHTSAResponseError
        ):

            self.client.fetch_complaints(
                self.request
            )


    def test_17_count_mismatch(self):

        self.get_mock.return_value = make_response({

            "count": 5,

            "results": [sample_complaint()]
        })

        with self.assertRaises(
            NHTSAResponseError
        ) as context:

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(

            context.exception.error_code,

            "COUNT_MISMATCH"
        )


    def test_18_partial_record_recovery(self):

        self.get_mock.return_value = make_response({

            "count": 2,

            "results": [

                sample_complaint(),

                {"odiNumber": -1}
            ]
        })

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertEqual(
            result.valid_record_count, 1
        )

        self.assertEqual(
            result.invalid_record_count, 1
        )

        self.assertTrue(result.warnings)


    def test_19_duplicate_odi_removed(self):

        self.get_mock.return_value = make_response({

            "count": 2,

            "results": [

                sample_complaint(),

                sample_complaint()
            ]
        })

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertEqual(
            result.valid_record_count, 1
        )

        self.assertEqual(
            result.duplicate_record_count, 1
        )


    def test_20_all_records_invalid(self):

        self.get_mock.return_value = make_response({

            "count": 1,

            "results": [
                {"odiNumber": -1}
            ]
        })

        with self.assertRaises(
            NHTSAResponseError
        ) as context:

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(

            context.exception.error_code,

            "ALL_RECORDS_INVALID"
        )


    def test_21_vin_excluded(self):

        self.get_mock.return_value = (
            make_response(valid_payload())
        )

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertNotIn(

            "vin",

            result.records[0].model_dump()
        )


    def test_22_unapproved_endpoint(self):

        self.client.api_url = (
            "https://example.com"
        )

        with self.assertRaises(
            NHTSASecurityError
        ):

            self.client.fetch_complaints(
                self.request
            )

        self.get_mock.assert_not_called()


    def test_23_response_size_limit(self):

        self.get_mock.return_value = (
            make_response(
                raw_content=b"x" * 101
            )
        )

        with patch(

            "integrations.nhtsa_client.MAX_RESPONSE_BYTES",

            100
        ):

            with self.assertRaises(
                NHTSAResponseError
            ) as context:

                self.client.fetch_complaints(
                    self.request
                )

        self.assertEqual(

            context.exception.error_code,

            "RESPONSE_TOO_LARGE"
        )


    def test_24_safe_metadata(self):

        self.get_mock.return_value = (
            make_response(valid_payload())
        )

        result = self.client.fetch_complaints(
            self.request
        )

        metadata = result.metadata()

        self.assertNotIn("records", metadata)

        self.assertNotIn("summary", metadata)

        self.assertNotIn("vin", metadata)

        self.assertEqual(

            len(metadata["response_sha256"]),

            64
        )


    def test_25_retry_after_exceeds_budget(self):

        self.get_mock.return_value = make_response(

            {},

            status=429,

            retry_after="120"
        )

        with self.assertRaises(NHTSAHTTPError):

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(
            self.get_mock.call_count, 1
        )

        self.sleep_mock.assert_not_called()


    def test_26_conflicting_duplicate_warning(self):

        duplicate = sample_complaint()

        duplicate["summary"] = (
            "Different fictional narrative."
        )

        self.get_mock.return_value = make_response({

            "count": 2,

            "results": [

                sample_complaint(),

                duplicate
            ]
        })

        result = self.client.fetch_complaints(
            self.request
        )

        self.assertEqual(
            result.duplicate_record_count, 1
        )

        self.assertTrue(

            any(

                "differing data" in warning

                for warning in result.warnings
            )
        )


    def test_27_redirect_rejected(self):

        self.get_mock.return_value = (
            make_response({}, status=302)
        )

        with self.assertRaises(NHTSAHTTPError):

            self.client.fetch_complaints(
                self.request
            )

        self.assertEqual(
            self.get_mock.call_count, 1
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
