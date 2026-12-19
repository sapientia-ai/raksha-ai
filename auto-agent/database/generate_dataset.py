
"""
Generate a deterministic synthetic automotive
investigation dataset and quality report.

Phase 3.2 - Step 2.1
Automotive Engineering Issue Investigation Agent
"""

import json
import hashlib

from pathlib import Path
from collections import Counter

from database.db_config import PROJECT_ROOT

from database.seed_schemas import (
    SyntheticDataset,
    SyntheticInvestigationCase,
    VehicleRecord,
    StandardReferenceRecord
)

from database.synthetic_scenarios import (
    SCENARIOS
)


# ==========================================
# 1. CONFIGURATION
# ==========================================

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "synthetic"
    / "vehicle_issues.json"
)

REPORT_FILE = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "synthetic_dataset_report.json"
)

EXPECTED_DISTRIBUTION = {
    "ADAS": 15,
    "Braking": 10,
    "Steering": 5,
    "EV Battery": 5,
    "Thermal Management": 5,
    "Electrical and Electronics": 5,
    "Powertrain": 5
}

EXPECTED_STATUS_DISTRIBUTION = {
    "open": 10,
    "investigating": 20,
    "resolved": 10,
    "closed": 10
}

DISCLAIMER = (
    "All vehicles, incidents, root causes and "
    "corrective actions in this dataset are fictional "
    "and intended solely for capstone evaluation. "
    "Confirmed root causes refer only to simulated "
    "findings. Standard references are unverified "
    "candidates and do not establish regulatory "
    "compliance."
)


# ==========================================
# 2. VEHICLE MASTER DATA
# ==========================================

VEHICLES = {

    "A": VehicleRecord(
        model="Prototype A",
        model_year=2025,
        vehicle_category="M1"
    ),

    "B": VehicleRecord(
        model="Prototype B",
        model_year=2026,
        vehicle_category="M1"
    ),

    "C": VehicleRecord(
        model="Prototype C",
        model_year=2025,
        vehicle_category="N1"
    ),

    "D": VehicleRecord(
        model="Prototype D",
        model_year=2025,
        vehicle_category="N2"
    ),

    "E": VehicleRecord(
        model="Prototype E",
        model_year=2026,
        vehicle_category="M2"
    ),

    "F": VehicleRecord(
        model="Prototype F",
        model_year=2026,
        vehicle_category="N1"
    )
}


# ==========================================
# 3. VEHICLE COMPATIBILITY
# ==========================================

def select_vehicle(
    system: str,
    component: str,
    index: int
) -> VehicleRecord:

    electric_components = {
        "Regenerative Braking",
        "Battery Cooling",
        "Traction Motor",
        "Inverter"
    }

    combustion_components = {
        "Engine Control",
        "Thermostat",
        "Transmission"
    }

    # EV-related investigations must use
    # fictional electric vehicles.

    if (
        system == "EV Battery"
        or component in electric_components
    ):

        candidates = ["B", "F"]

    # Combustion-related investigations.

    elif component in combustion_components:

        candidates = ["A", "C", "D", "E"]

    # Commercial vehicle braking scenario.

    elif component == "EBD":

        candidates = ["D", "E"]

    # ADAS investigations across categories.

    elif system == "ADAS":

        candidates = [
            "A", "B", "C",
            "F", "D", "E"
        ]

    else:

        candidates = list(VEHICLES.keys())

    # Deterministic vehicle selection.

    key = candidates[index % len(candidates)]

    return VEHICLES[key]


# ==========================================
# 4. INVESTIGATION LIFECYCLE
# ==========================================

def select_status(index: int) -> str:

    statuses = [
        "open",
        "investigating",
        "investigating",
        "resolved",
        "closed"
    ]

    return statuses[index % len(statuses)]


def build_investigation_findings(
    scenario,
    status: str
) -> dict:

    # Open investigations do not have
    # established root-cause findings.

    if status == "open":

        return {
            "root_cause": None,
            "root_cause_status": "unknown",
            "corrective_action": None
        }

    # Investigations in progress contain
    # hypothetical root causes.

    if status == "investigating":

        return {
            "root_cause": (
                "Simulated hypothesis: "
                + scenario.root_cause
            ),
            "root_cause_status": "hypothesized",
            "corrective_action": None
        }

    # Resolved and closed cases contain
    # confirmed findings within the
    # fictional scenario only.

    return {
        "root_cause": (
            "Confirmed within fictional scenario: "
            + scenario.root_cause
        ),

        "root_cause_status": "confirmed",

        "corrective_action": (
            "Simulated corrective action: "
            + scenario.corrective_action
        )
    }


# ==========================================
# 5. CANDIDATE STANDARD REFERENCES
# ==========================================

def get_standard_references(
    system: str,
    component: str,
    vehicle_category: str
) -> list[StandardReferenceRecord]:

    references = []

    # AEBS standards previously encountered
    # during automotive RAG development.
    #
    # These references are candidates only.
    # Applicability must be independently
    # verified using the knowledge search tool.

    if component == "AEBS":

        if vehicle_category in {"M1", "N1"}:

            standard_id = "AIS-185"

        elif vehicle_category in {
            "M2", "M3", "N2", "N3"
        }:

            standard_id = "AIS-162"

        else:

            return references

        references.append(
            StandardReferenceRecord(
                standard_id=standard_id,
                relevance_note=(
                    "Candidate AEBS reference. "
                    "Verify vehicle applicability, "
                    "revision and requirements "
                    "using the knowledge search tool."
                )
            )
        )

    elif system == "Braking":

        references.append(
            StandardReferenceRecord(
                standard_id="AIS-150",
                relevance_note=(
                    "Candidate braking-system "
                    "reference. Exact applicability "
                    "to this vehicle and component "
                    "has not been verified."
                )
            )
        )

    # Do not invent standard references
    # for other engineering systems.

    return references


# ==========================================
# 6. GENERATE SYNTHETIC DATASET
# ==========================================

def generate_dataset() -> SyntheticDataset:

    cases = []

    index = 0

    for system, scenarios in SCENARIOS.items():

        for scenario in scenarios:

            # Select compatible vehicle.

            vehicle = select_vehicle(
                system=system,
                component=scenario.component,
                index=index
            )

            # Assign investigation status.

            status = select_status(index)

            # Build root-cause and corrective
            # action information.

            findings = (
                build_investigation_findings(
                    scenario=scenario,
                    status=status
                )
            )

            # Assign candidate standards.

            references = get_standard_references(
                system=system,
                component=scenario.component,
                vehicle_category=(
                    vehicle.vehicle_category
                )
            )

            # Construct and validate
            # individual investigation case.

            case = SyntheticInvestigationCase(

                case_id=f"INV-{index + 1:03d}",

                vehicle=vehicle,

                system=system,

                component=scenario.component,

                issue_title=scenario.title,

                issue_description=(
                    "Synthetic investigation: "
                    + scenario.description
                ),

                operating_conditions=(
                    scenario.conditions
                ),

                severity=scenario.severity,

                status=status,

                source_type="synthetic",

                standard_references=references,

                **findings
            )

            cases.append(case)

            index += 1

    # Construct and validate complete dataset.

    dataset = SyntheticDataset(
        disclaimer=DISCLAIMER,
        cases=cases
    )

    # Validate expected distributions.

    validate_distribution(dataset)

    return dataset


# ==========================================
# 7. DISTRIBUTION VALIDATION
# ==========================================

def validate_distribution(
    dataset: SyntheticDataset
):

    # Engineering system distribution.

    system_counts = Counter(
        case.system.value
        for case in dataset.cases
    )

    if dict(system_counts) != EXPECTED_DISTRIBUTION:

        raise ValueError(
            "Unexpected system distribution: "
            f"{dict(system_counts)}"
        )

    # Investigation lifecycle distribution.

    status_counts = Counter(
        case.status.value
        for case in dataset.cases
    )

    if (
        dict(status_counts)
        != EXPECTED_STATUS_DISTRIBUTION
    ):

        raise ValueError(
            "Unexpected lifecycle distribution: "
            f"{dict(status_counts)}"
        )


# ==========================================
# 8. DATASET QUALITY REPORT
# ==========================================

def build_quality_report(
    dataset: SyntheticDataset,
    dataset_sha256: str
) -> dict:

    cases = dataset.cases

    # Unique vehicle configurations.

    unique_vehicles = {
        (
            case.vehicle.make,
            case.vehicle.model,
            case.vehicle.model_year,
            case.vehicle.vehicle_category
        )
        for case in cases
    }

    # Unique system/component combinations.

    unique_system_components = {
        (
            case.system.value,
            case.component
        )
        for case in cases
    }

    # Mandatory field completeness.

    required_fields = [
        "case_id",
        "vehicle",
        "system",
        "component",
        "issue_title",
        "issue_description",
        "operating_conditions",
        "severity",
        "status",
        "root_cause_status",
        "source_type"
    ]

    total_required_values = (
        len(cases) * len(required_fields)
    )

    populated_required_values = sum(
        getattr(case, field) is not None
        and getattr(case, field) != ""
        for case in cases
        for field in required_fields
    )

    # Standard reference coverage.

    referenced_cases = sum(
        bool(case.standard_references)
        for case in cases
    )

    return {

        "dataset_version": dataset.dataset_version,

        "dataset_name": dataset.dataset_name,

        "dataset_sha256": dataset_sha256,

        "total_cases": len(cases),

        "valid_cases": len(cases),

        "invalid_cases": 0,

        "schema_validation_passed": True,

        "duplicate_case_ids": (
            len(cases)
            - len({
                case.case_id
                for case in cases
            })
        ),

        "unique_vehicles": len(unique_vehicles),

        "unique_systems": len({
            case.system.value
            for case in cases
        }),

        "unique_system_components": len(
            unique_system_components
        ),

        "system_distribution": dict(
            Counter(
                case.system.value
                for case in cases
            )
        ),

        "severity_distribution": dict(
            Counter(
                case.severity.value
                for case in cases
            )
        ),

        "status_distribution": dict(
            Counter(
                case.status.value
                for case in cases
            )
        ),

        "root_cause_status_distribution": dict(
            Counter(
                case.root_cause_status.value
                for case in cases
            )
        ),

        "vehicle_category_distribution": dict(
            Counter(
                case.vehicle.vehicle_category
                for case in cases
            )
        ),

        "source_distribution": dict(
            Counter(
                case.source_type
                for case in cases
            )
        ),

        "required_field_completeness_percent": round(
            populated_required_values
            / total_required_values * 100,
            2
        ),

        "cases_with_standard_references": (
            referenced_cases
        ),

        "standard_reference_coverage_percent": round(
            referenced_cases / len(cases) * 100,
            2
        ),

        "standard_reference_distribution": dict(
            Counter(
                reference.standard_id
                for case in cases
                for reference in case.standard_references
            )
        ),

        "system_distribution_valid": True,

        "status_distribution_valid": True,

        "disclaimer": dataset.disclaimer
    }


# ==========================================
# 9. ATOMIC FILE WRITING
# ==========================================

def atomic_write(
    output_path: Path,
    content: bytes
):

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = output_path.with_suffix(
        output_path.suffix + ".tmp"
    )

    try:

        temporary_path.write_bytes(content)

        temporary_path.replace(output_path)

    finally:

        if temporary_path.exists():

            temporary_path.unlink()


# ==========================================
# 10. DATASET SERIALIZATION
# ==========================================

def serialize_dataset(
    dataset: SyntheticDataset
) -> bytes:

    return (
        json.dumps(
            dataset.model_dump(mode="json"),
            indent=4,
            ensure_ascii=False,
            sort_keys=True
        ) + "\n"
    ).encode("utf-8")


# ==========================================
# 11. MAIN EXECUTION
# ==========================================

def main():

    # Generate validated dataset.

    dataset = generate_dataset()

    # Convert dataset into deterministic
    # JSON bytes.

    dataset_bytes = serialize_dataset(dataset)

    # Calculate SHA-256 fingerprint.

    dataset_sha256 = hashlib.sha256(
        dataset_bytes
    ).hexdigest()

    # Build dataset quality report.

    report = build_quality_report(
        dataset=dataset,
        dataset_sha256=dataset_sha256
    )

    # Save synthetic dataset.

    atomic_write(
        OUTPUT_FILE,
        dataset_bytes
    )

    # Save quality report.

    atomic_write(
        REPORT_FILE,
        (
            json.dumps(
                report,
                indent=4,
                ensure_ascii=False
            ) + "\n"
        ).encode("utf-8")
    )

    # Display results.

    print("\n" + "=" * 70)

    print("SYNTHETIC DATASET GENERATION REPORT")

    print("=" * 70)

    print(json.dumps(report, indent=4))

    print(f"\nDataset saved: {OUTPUT_FILE}")

    print(f"Report saved: {REPORT_FILE}")


if __name__ == "__main__":

    main()

