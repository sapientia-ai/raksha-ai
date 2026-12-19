
"""
Regression tests for synthetic dataset generation.

No production database or dataset files are modified.
"""

import hashlib
import json
import unittest

from collections import Counter
from pydantic import ValidationError

from database.seed_schemas import (
    SyntheticDataset,
    SyntheticInvestigationCase,
    VehicleRecord,
    StandardReferenceRecord
)

from database.generate_dataset import (
    generate_dataset,
    serialize_dataset,
    build_quality_report,
    EXPECTED_DISTRIBUTION,
    EXPECTED_STATUS_DISTRIBUTION,
    VEHICLES
)

class TestSyntheticDataset(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.dataset = generate_dataset()


    def get_case_payload(self):

        return self.dataset.cases[0].model_dump()


    # T01: Dataset size

    def test_01_case_count(self):

        self.assertEqual(
            len(self.dataset.cases),
            50
        )


    # T02: Unique IDs

    def test_02_unique_ids(self):

        ids = {
            case.case_id
            for case in self.dataset.cases
        }

        self.assertEqual(len(ids), 50)


    # T03: System distribution

    
    def test_03_system_distribution(self):

        dataset = generate_dataset()

        distribution = Counter(
            case.system.value
            for case in dataset.cases
        )

        self.assertEqual(
            dict(distribution),
            EXPECTED_DISTRIBUTION
        )



    # T04: Reproducibility

    def test_04_reproducibility(self):

        second_dataset = generate_dataset()

        self.assertEqual(
            self.dataset.model_dump_json(),
            second_dataset.model_dump_json()
        )


    # T05: Synthetic provenance

    def test_05_synthetic_source(self):

        self.assertTrue(
            all(
                case.source_type == "synthetic"
                for case in self.dataset.cases
            )
        )


    # T06: Invalid severity

    def test_06_invalid_severity(self):

        payload = self.get_case_payload()

        payload["severity"] = "extreme"

        with self.assertRaises(ValidationError):

            SyntheticInvestigationCase.model_validate(
                payload
            )


    # T07: Missing mandatory field

    def test_07_missing_title(self):

        payload = self.get_case_payload()

        del payload["issue_title"]

        with self.assertRaises(ValidationError):

            SyntheticInvestigationCase.model_validate(
                payload
            )


    # T08: Unexpected field

    def test_08_extra_field(self):

        payload = self.get_case_payload()

        payload["bypass_validation"] = True

        with self.assertRaises(ValidationError):

            SyntheticInvestigationCase.model_validate(
                payload
            )


    # T09: Invalid root cause

    def test_09_missing_confirmed_cause(self):

        payload = self.get_case_payload()

        payload["root_cause_status"] = "confirmed"

        payload["root_cause"] = None

        with self.assertRaises(ValidationError):

            SyntheticInvestigationCase.model_validate(
                payload
            )


    # T10: Closed case without action

    def test_10_closed_without_action(self):

        payload = self.get_case_payload()

        payload["status"] = "closed"

        payload["root_cause_status"] = "confirmed"

        payload["root_cause"] = "Synthetic finding"

        payload["corrective_action"] = None

        with self.assertRaises(ValidationError):

            SyntheticInvestigationCase.model_validate(
                payload
            )


    # T11: Duplicate case IDs

    def test_11_duplicate_case_ids(self):

        payload = self.dataset.model_dump()

        payload["cases"][1]["case_id"] = (
            payload["cases"][0]["case_id"]
        )

        with self.assertRaises(ValidationError):

            SyntheticDataset.model_validate(
                payload
            )


    # T12: Incorrect data source

    def test_12_invalid_source_type(self):

        payload = self.get_case_payload()

        payload["source_type"] = "real_oem_data"

        with self.assertRaises(ValidationError):

            SyntheticInvestigationCase.model_validate(
                payload
            )


    # T13: Candidate standard references

    def test_13_candidate_references(self):

        references = [
            reference
            for case in self.dataset.cases
            for reference in case.standard_references
        ]

        self.assertGreater(len(references), 0)

        self.assertTrue(
            all(
                reference.verification_status
                == "candidate"
                for reference in references
            )
        )


    # T14: EV compatibility

    
    def test_14_ev_compatibility(self):

        dataset = generate_dataset()

        ev_models = {
            VEHICLES["B"].model,
            VEHICLES["F"].model
        }

        ev_components = {
            "Regenerative Braking",
            "Battery Cooling",
            "Traction Motor",
            "Inverter"
        }

        checked_cases = 0

        for case in dataset.cases:

            if (
                case.system.value == "EV Battery"
                or case.component in ev_components
            ):

                checked_cases += 1

                self.assertIn(
                    case.vehicle.model,
                    ev_models,
                    msg=(
                        f"{case.case_id}: "
                        f"{case.component} requires "
                        "an electric vehicle."
                    )
                )

        self.assertGreater(checked_cases, 0)


    # T15: ICE compatibility

    
    def test_15_ice_compatibility(self):

        dataset = generate_dataset()

        ice_models = {
            VEHICLES["A"].model,
            VEHICLES["C"].model,
            VEHICLES["D"].model,
            VEHICLES["E"].model
        }

        ice_components = {
            "Engine Control",
            "Thermostat",
            "Transmission"
        }

        checked_cases = 0

        for case in dataset.cases:

            if case.component in ice_components:

                checked_cases += 1

                self.assertIn(
                    case.vehicle.model,
                    ice_models,
                    msg=(
                        f"{case.case_id}: "
                        f"{case.component} requires "
                        "an assigned ICE vehicle "
                        "in this synthetic dataset."
                    )
                )

        self.assertGreater(checked_cases, 0)



    # T16: Completeness

    
    def test_16_completeness(self):

        dataset = generate_dataset()

        dataset_bytes = serialize_dataset(dataset)

        dataset_sha256 = hashlib.sha256(
            dataset_bytes
        ).hexdigest()

        report = build_quality_report(
            dataset=dataset,
            dataset_sha256=dataset_sha256
        )

        self.assertEqual(
            report["required_field_completeness_percent"],
            100.0
        )

        self.assertTrue(
            report["schema_validation_passed"]
        )

        self.assertEqual(
            report["invalid_cases"],
            0
        )

        self.assertEqual(
            report["duplicate_case_ids"],
            0
        )

        self.assertEqual(
            report["total_cases"],
            50
        )


    # T17: Status distribution

    def test_17_status_distribution(self):

        distribution = Counter(
            case.status
            for case in self.dataset.cases
        )

        self.assertEqual(
            dict(distribution),
            {
                "open": 10,
                "investigating": 20,
                "resolved": 10,
                "closed": 10
            }
        )


    # T18: Strict data types

    def test_18_invalid_year_type(self):

        payload = self.get_case_payload()

        payload["vehicle"]["model_year"] = "2025"

        with self.assertRaises(ValidationError):

            SyntheticInvestigationCase.model_validate(
                payload
            )


    # T19: Duplicate standard reference

    def test_19_duplicate_reference(self):

        case = next(
            case
            for case in self.dataset.cases
            if case.standard_references
        )

        payload = case.model_dump()

        payload["standard_references"].append(
            payload["standard_references"][0].copy()
        )

        with self.assertRaises(ValidationError):

            SyntheticInvestigationCase.model_validate(
                payload
            )


    # T20: JSON round-trip validation

    def test_20_json_round_trip(self):

        serialized = (
            self.dataset.model_dump_json()
        )

        reconstructed = (
            SyntheticDataset.model_validate_json(
                serialized
            )
        )

        self.assertEqual(
            reconstructed,
            self.dataset
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
