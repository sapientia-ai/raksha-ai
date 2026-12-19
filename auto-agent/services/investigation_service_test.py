
"""
Offline tests for unified investigation retrieval.

Uses a temporary seeded SQLite database and
fictional mocked NHTSA responses.
"""

import sqlite3
import tempfile
import unittest

from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import MagicMock

from pydantic import ValidationError

from database.initialize_db import (
    initialize_database
)

from database.generate_dataset import (
    generate_dataset
)

from database.seed_data import (
    seed_database
)

from database.issue_repository import (
    AutomotiveIssueRepository
)

from integrations.nhtsa_schemas import (
    NHTSAComplaintSearchInput,
    NHTSAComplaintSearchResponse,
    NormalizedComplaint,
    NormalizedVehicle
)

from integrations.nhtsa_config import (
    NHTSA_API_URL
)

from services.investigation_schemas import (
    UnifiedIssueSearchInput,
    UnifiedIssueSearchResponse
)

from services.investigation_service import (
    UnifiedInvestigationService
)


def local_request(**filters):

    return {

        "source": "local",

        "local_query": {

            "limit": 5,

            **filters
        }
    }


def public_request(**filters):

    return {

        "source": "public",

        "public_query": {

            "make": "Nissan",

            "model": "Rogue",

            "model_year": 2019,

            "limit": 5,

            **filters
        }
    }


def combined_request():

    return {

        "source": "both",

        "local_query": {

            "system": "ADAS",

            "component": "AEBS",

            "limit": 5
        },

        "public_query": {

            "make": "Nissan",

            "model": "Rogue",

            "model_year": 2019,

            "component": "AEBS",

            "limit": 5
        }
    }


def mock_public_response(

    query,

    status="success"
):

    if isinstance(query, dict):

        query = (
            NHTSAComplaintSearchInput
            .model_validate(query)
        )

    results = []

    if status in ("success", "partial"):

        results.append(

            NormalizedComplaint(

                complaint_id="NHTSA-12345678",

                odi_number=12345678,

                vehicles=[

                    NormalizedVehicle(

                        make=query.make,

                        model=query.model,

                        model_year=query.model_year,

                        product_type="Vehicle"
                    )
                ],

                components_raw=(
                    "FORWARD COLLISION AVOIDANCE"
                ),

                summary=(
                    "Fictional unexpected braking "
                    "complaint for unit testing."
                ),

                source_url=NHTSA_API_URL,

                retrieved_at=datetime.now(
                    timezone.utc
                ),

                redaction_status=(
                    "pattern_redaction_applied"
                )
            )
        )

    count = len(results)

    return NHTSAComplaintSearchResponse(

        status=status,

        request=query,

        api_record_count=(
            count + int(status == "partial")
        ),

        normalized_record_count=count,

        invalid_record_count=int(
            status == "partial"
        ),

        duplicate_record_count=0,

        total_matches=count,

        result_count=count,

        has_more=False,

        api_latency_ms=100,

        total_latency_ms=110,

        results=results,

        error_code=(

            "CONNECTION_ERROR"

            if status == "error"

            else None
        ),

        error_message=(

            "Mock API unavailable."

            if status == "error"

            else None
        )
    ).model_dump(mode="json")


class TestUnifiedInvestigationService(
    unittest.TestCase
):

    @classmethod
    def setUpClass(cls):

        temporary_directory = (
            tempfile.TemporaryDirectory()
        )

        cls.addClassCleanup(
            temporary_directory.cleanup
        )

        cls.db_path = (

            Path(temporary_directory.name)

            / "test.db"
        )

        initialize_database(
            cls.db_path
        )

        dataset = generate_dataset()

        seed_database(
            dataset,
            cls.db_path
        )

        cls.repository = (
            AutomotiveIssueRepository(
                cls.db_path
            )
        )

    def setUp(self):

        self.public_service = MagicMock()

        self.public_service.search.side_effect = (
            mock_public_response
        )

        self.service = (
            UnifiedInvestigationService(

                repository=self.repository,

                nhtsa_service=self.public_service
            )
        )

    # ======================================
    # REQUEST VALIDATION
    # ======================================

    def test_01_local_request_valid(self):

        request = (
            UnifiedIssueSearchInput.model_validate(
                local_request()
            )
        )

        self.assertEqual(
            request.source,
            "local"
        )

    def test_02_public_request_valid(self):

        request = (
            UnifiedIssueSearchInput.model_validate(
                public_request()
            )
        )

        self.assertEqual(
            request.source,
            "public"
        )

    def test_03_combined_request_valid(self):

        request = (
            UnifiedIssueSearchInput.model_validate(
                combined_request()
            )
        )

        self.assertIsNotNone(
            request.local_query
        )

        self.assertIsNotNone(
            request.public_query
        )

    def test_04_missing_local_query(self):

        with self.assertRaises(ValidationError):

            UnifiedIssueSearchInput(
                source="local"
            )

    def test_05_missing_public_query(self):

        with self.assertRaises(ValidationError):

            UnifiedIssueSearchInput(
                source="public"
            )

    def test_06_missing_combined_query(self):

        with self.assertRaises(ValidationError):

            UnifiedIssueSearchInput(

                source="both",

                local_query={"limit": 5}
            )

    def test_07_unrequested_source_rejected(self):

        request = combined_request()

        request["source"] = "local"

        with self.assertRaises(ValidationError):

            UnifiedIssueSearchInput.model_validate(
                request
            )

    def test_08_synthetic_vehicle_rejected(self):

        with self.assertRaises(ValidationError):

            UnifiedIssueSearchInput.model_validate(

                public_request(

                    make="Synthetic Motors",

                    model="Prototype A"
                )
            )

    # ======================================
    # RETRIEVAL TESTS
    # ======================================

    def test_09_local_exact_case(self):

        response = self.service.search(

            local_request(case_id="INV-001")
        )

        self.assertEqual(
            response["status"],
            "success"
        )

        self.assertEqual(

            response["local"]["result_count"],

            1
        )

        self.assertEqual(

            response["local"]["local_data"]
            ["results"][0]["case_id"],

            "INV-001"
        )

    def test_10_local_only_no_public_call(self):

        self.service.search(
            local_request()
        )

        self.public_service.search.assert_not_called()

    def test_11_public_only(self):

        response = self.service.search(
            public_request()
        )

        self.assertEqual(

            response["local"]["status"],

            "not_requested"
        )

        self.assertEqual(

            response["public"]["result_count"],

            1
        )

    def test_12_public_only_no_local_call(self):

        repository = MagicMock()

        service = UnifiedInvestigationService(

            repository=repository,

            nhtsa_service=self.public_service
        )

        service.search(public_request())

        repository.search.assert_not_called()

    def test_13_combined_retrieval(self):

        response = self.service.search(
            combined_request()
        )

        self.assertEqual(
            response["status"],
            "success"
        )

        self.assertEqual(

            response["local"]["result_count"],

            2
        )

        self.assertEqual(

            response["public"]["result_count"],

            1
        )

        self.assertEqual(
            response["total_results"],
            3
        )

    def test_14_local_no_results(self):

        response = self.service.search(

            local_request(case_id="INV-999")
        )

        self.assertEqual(
            response["status"],
            "no_results"
        )

    def test_15_public_no_results(self):

        self.public_service.search.side_effect = (

            lambda query: mock_public_response(
                query,
                "no_results"
            )
        )

        response = self.service.search(
            public_request()
        )

        self.assertEqual(
            response["status"],
            "no_results"
        )

    def test_16_combined_no_results(self):

        request = combined_request()

        request["local_query"] = {
            "case_id": "INV-999"
        }

        self.public_service.search.side_effect = (

            lambda query: mock_public_response(
                query,
                "no_results"
            )
        )

        response = self.service.search(request)

        self.assertEqual(
            response["status"],
            "no_results"
        )

    # ======================================
    # FAILURE AND RECOVERY TESTS
    # ======================================

    def test_17_public_failure_local_survives(self):

        self.public_service.search.side_effect = (

            lambda query: mock_public_response(
                query,
                "error"
            )
        )

        response = self.service.search(
            combined_request()
        )

        self.assertEqual(
            response["status"],
            "partial"
        )

        self.assertEqual(

            response["local"]["result_count"],

            2
        )

        self.assertEqual(

            response["public"]["status"],

            "error"
        )

    def test_18_local_failure_public_survives(self):

        repository = MagicMock()

        repository.search.side_effect = (
            sqlite3.OperationalError(
                "Mock database unavailable"
            )
        )

        service = UnifiedInvestigationService(

            repository=repository,

            nhtsa_service=self.public_service
        )

        response = service.search(
            combined_request()
        )

        self.assertEqual(
            response["status"],
            "partial"
        )

        self.assertEqual(

            response["public"]["result_count"],

            1
        )

    def test_19_all_sources_failed(self):

        repository = MagicMock()

        repository.search.side_effect = (
            sqlite3.OperationalError()
        )

        self.public_service.search.side_effect = (

            lambda query: mock_public_response(
                query,
                "error"
            )
        )

        service = UnifiedInvestigationService(

            repository=repository,

            nhtsa_service=self.public_service
        )

        response = service.search(
            combined_request()
        )

        self.assertEqual(
            response["status"],
            "error"
        )

        self.assertEqual(
            response["failed_source_count"],
            2
        )

    def test_20_public_partial_response(self):

        self.public_service.search.side_effect = (

            lambda query: mock_public_response(
                query,
                "partial"
            )
        )

        response = self.service.search(
            combined_request()
        )

        self.assertEqual(
            response["status"],
            "partial"
        )

        self.assertEqual(
            response["total_results"],
            3
        )

    def test_21_malformed_public_response(self):

        self.public_service.search.side_effect = None

        self.public_service.search.return_value = {
            "invalid": "response"
        }

        response = self.service.search(
            combined_request()
        )

        self.assertEqual(
            response["status"],
            "partial"
        )

        self.assertEqual(

            response["public"]["error_code"],

            "PUBLIC_RESPONSE_INVALID"
        )

    def test_22_invalid_input_no_execution(self):

        with self.assertRaises(ValidationError):

            self.service.search({

                "source": "public"
            })

        self.public_service.search.assert_not_called()

    # ======================================
    # PROVENANCE AND RESPONSE TESTS
    # ======================================

    def test_23_provenance_separation(self):

        response = self.service.search(
            combined_request()
        )

        local_record = (

            response["local"]["local_data"]
            ["results"][0]
        )

        public_record = (

            response["public"]["public_data"]
            ["results"][0]
        )

        self.assertEqual(

            local_record["source_type"],

            "synthetic"
        )

        self.assertEqual(

            public_record["source_type"],

            "public_complaint"
        )

        self.assertEqual(

            public_record["root_cause_status"],

            "unknown"
        )

    def test_24_response_schema_validation(self):

        response = self.service.search(
            combined_request()
        )

        validated = (

            UnifiedIssueSearchResponse
            .model_validate(response)
        )

        self.assertEqual(
            validated.requested_source_count,
            2
        )

    def test_25_count_consistency(self):

        response = self.service.search(
            combined_request()
        )

        self.assertEqual(

            response["total_matches"],

            response["local"]["total_matches"]

            + response["public"]["total_matches"]
        )

        self.assertEqual(

            response["total_results"],

            response["local"]["result_count"]

            + response["public"]["result_count"]
        )

    def test_26_invalid_aggregate_rejected(self):

        response = self.service.search(
            combined_request()
        )

        response["total_results"] = 999

        with self.assertRaises(ValidationError):

            UnifiedIssueSearchResponse.model_validate(
                response
            )

    def test_27_latency_recorded(self):

        response = self.service.search(
            combined_request()
        )

        self.assertGreaterEqual(

            response["total_latency_ms"],

            0
        )

    def test_28_external_dependency_not_closed(self):

        self.service.close()

        self.public_service.close.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)
