
"""
Unit tests for investigation case creation schemas.

No database connection, MCP server or LLM required.
"""

import unittest

from copy import deepcopy
from datetime import date

from pydantic import ValidationError

from database.case_creation_schemas import (
    CaseCreationInput,
    CaseCreationResponse,
    InvestigationDraft,
    DuplicateCandidate
)


# ==================================================
# 1. Test data
# ==================================================

def valid_case():

    return {
        "vehicle": {
            "make": "Synthetic Motors",
            "model": "Prototype A",
            "model_year": 2025,
            "vehicle_category": "M1"
        },

        "system": "ADAS",

        "component": "AEBS",

        "issue_title":
            "Unexpected emergency braking",

        "issue_description":
            "Emergency braking occurs without "
            "a visible obstacle.",

        "operating_conditions":
            "Highway driving during heavy rain",

        "severity": "high",

        "standard_references": [
            {
                "standard_id": "AIS-185",
                "clause": "",
                "relevance_note":
                    "Candidate AEBS reference."
            }
        ]
    }


def valid_draft():

    return InvestigationDraft(
        draft_id="DRAFT-TEST-001",

        # Placeholder hash for schema testing only.
        draft_hash="a" * 64,

        case=CaseCreationInput.model_validate(
            valid_case()
        )
    )


# ==================================================
# 2. Input validation tests
# ==================================================

class TestCaseCreationInput(unittest.TestCase):

    def test_01_valid_input(self):

        case = CaseCreationInput.model_validate(
            valid_case()
        )

        self.assertEqual(
            case.component,
            "AEBS"
        )

    def test_02_missing_title(self):

        data = valid_case()

        del data["issue_title"]

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_03_empty_description(self):

        data = valid_case()

        data["issue_description"] = ""

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_04_invalid_severity(self):

        data = valid_case()

        data["severity"] = "urgent"

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_05_invalid_system(self):

        data = valid_case()

        data["system"] = "Unknown System"

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_06_invalid_vehicle_category(self):

        data = valid_case()

        data["vehicle"]["vehicle_category"] = "X1"

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_07_invalid_model_year(self):

        data = valid_case()

        data["vehicle"]["model_year"] = (
            date.today().year + 5
        )

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_08_string_model_year(self):

        data = valid_case()

        data["vehicle"]["model_year"] = "2025"

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_09_unknown_field(self):

        data = valid_case()

        data["unknown_field"] = "unexpected"

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_10_llm_cannot_set_approval(self):

        data = valid_case()

        data["approved"] = True

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_11_llm_cannot_set_status(self):

        data = valid_case()

        data["status"] = "resolved"

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_12_llm_cannot_set_root_cause(self):

        data = valid_case()

        data["root_cause"] = "Confirmed sensor failure"

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_13_invalid_standard_identifier(self):

        data = valid_case()

        data["standard_references"][0][
            "standard_id"
        ] = "INVALID-150"

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_14_duplicate_standard_reference(self):

        data = valid_case()

        data["standard_references"].append(
            deepcopy(
                data["standard_references"][0]
            )
        )

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_15_control_characters(self):

        data = valid_case()

        data["issue_title"] = (
            "Unexpected braking\x00"
        )

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_16_optional_standard_references(self):

        data = valid_case()

        del data["standard_references"]

        case = CaseCreationInput.model_validate(data)

        self.assertEqual(
            case.standard_references,
            []
        )

    def test_17_description_length_limit(self):

        data = valid_case()

        data["issue_description"] = "A" * 2001

        with self.assertRaises(ValidationError):

            CaseCreationInput.model_validate(data)

    def test_18_standard_normalization(self):

        data = valid_case()

        data["standard_references"][0][
            "standard_id"
        ] = "ais-185"

        case = CaseCreationInput.model_validate(data)

        self.assertEqual(
            case.standard_references[0].standard_id,
            "AIS-185"
        )


# ==================================================
# 3. Draft validation tests
# ==================================================

class TestInvestigationDraft(unittest.TestCase):

    def test_19_default_draft_state(self):

        draft = valid_draft()

        self.assertEqual(draft.status, "open")

        self.assertEqual(
            draft.root_cause_status,
            "unknown"
        )

        self.assertIsNone(draft.root_cause)

        self.assertIsNone(draft.corrective_action)

        self.assertFalse(
            draft.regulatory_compliance_verified
        )

    def test_20_invalid_draft_hash(self):

        data = valid_draft().model_dump()

        data["draft_hash"] = "invalid-hash"

        with self.assertRaises(ValidationError):

            InvestigationDraft.model_validate(data)

    def test_21_confirmed_root_cause_rejected(self):

        data = valid_draft().model_dump()

        data["root_cause_status"] = "confirmed"

        with self.assertRaises(ValidationError):

            InvestigationDraft.model_validate(data)

    def test_22_compliance_claim_rejected(self):

        data = valid_draft().model_dump()

        data["regulatory_compliance_verified"] = True

        with self.assertRaises(ValidationError):

            InvestigationDraft.model_validate(data)


# ==================================================
# 4. Response validation tests
# ==================================================

class TestCaseCreationResponse(unittest.TestCase):

    def test_23_approval_required_response(self):

        response = CaseCreationResponse(
            status="approval_required",
            message="Review the investigation draft.",
            case_created=False,
            approval_required=True,
            draft=valid_draft()
        )

        self.assertFalse(response.case_created)

        self.assertTrue(response.approval_required)

    def test_24_approval_without_draft_rejected(self):

        with self.assertRaises(ValidationError):

            CaseCreationResponse(
                status="approval_required",
                message="Approval required.",
                case_created=False,
                approval_required=True
            )

    def test_25_duplicate_response(self):

        response = CaseCreationResponse(
            status="duplicate_detected",
            message="Matching investigation exists.",
            case_created=False,
            approval_required=False,
            duplicate_cases=[
                DuplicateCandidate(
                    case_id="INV-001",
                    issue_title="Unexpected braking",
                    similarity_score=1.0,
                    match_type="exact_title"
                )
            ]
        )

        self.assertEqual(
            len(response.duplicate_cases),
            1
        )

    def test_26_duplicate_without_candidates(self):

        with self.assertRaises(ValidationError):

            CaseCreationResponse(
                status="duplicate_detected",
                message="Duplicate found.",
                case_created=False,
                approval_required=False
            )

    def test_27_created_response(self):

        response = CaseCreationResponse(
            status="created",
            message="Investigation created.",
            case_created=True,
            approval_required=False,
            case_id="INV-051"
        )

        self.assertEqual(
            response.case_id,
            "INV-051"
        )

    def test_28_created_without_case_id(self):

        with self.assertRaises(ValidationError):

            CaseCreationResponse(
                status="created",
                message="Investigation created.",
                case_created=True,
                approval_required=False
            )

    def test_29_unapproved_creation_claim(self):

        with self.assertRaises(ValidationError):

            CaseCreationResponse(
                status="approval_required",
                message="Approval pending.",
                case_created=True,
                approval_required=True,
                draft=valid_draft()
            )

    def test_30_error_without_error_code(self):

        with self.assertRaises(ValidationError):

            CaseCreationResponse(
                status="error",
                message="Operation failed.",
                case_created=False,
                approval_required=False
            )

    def test_31_invalid_similarity_score(self):

        with self.assertRaises(ValidationError):

            DuplicateCandidate(
                case_id="INV-001",
                issue_title="Unexpected braking",
                similarity_score=1.5,
                match_type="similar_text"
            )

    def test_32_rejected_response(self):

        response = CaseCreationResponse(
            status="rejected",
            message="Human rejected the draft.",
            case_created=False,
            approval_required=False
        )

        self.assertFalse(response.case_created)


# ==================================================
# 5. Entry point
# ==================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
