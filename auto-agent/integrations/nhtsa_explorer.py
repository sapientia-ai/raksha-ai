
"""
NHTSA public API connectivity and response exploration.

Phase 3.2.5.2

This script inspects the external API contract before
implementing the reusable NHTSA client.
"""

import json
import hashlib

from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from time import perf_counter

import truststore

# Use the operating system's trusted certificates.
truststore.inject_into_ssl()

import requests


# ==========================================
# 1. CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(
    __file__
).resolve().parents[1]

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "evaluation"
    / "nhtsa_api_exploration.json"
)

API_URL = (
    "https://api.nhtsa.gov"
    "/complaints/complaintsByVehicle"
)

CONNECT_TIMEOUT = 10

READ_TIMEOUT = 60

MAX_RESPONSE_BYTES = 20 * 1024 * 1024

TEST_VEHICLE = {

    "make": "Nissan",

    "model": "Rogue",

    "modelYear": 2019
}


# ==========================================
# 2. FETCH PUBLIC COMPLAINTS
# ==========================================

def fetch_complaints(params):

    start_time = perf_counter()

    with requests.get(

        API_URL,

        params=params,

        timeout=(
            CONNECT_TIMEOUT,
            READ_TIMEOUT
        ),

        headers={
            "Accept": "application/json",
            "User-Agent": (
                "Automotive-Investigation-"
                "Academic-Capstone/1.0"
            )
        },

        verify=True,

        allow_redirects=False,

        stream=True

    ) as response:

        if response.status_code != 200:

            raise RuntimeError(
                f"Unexpected HTTP status: "
                f"{response.status_code}"
            )

        content_type = response.headers.get(
            "Content-Type",
            ""
        )

        if "application/json" not in content_type.lower():

            raise ValueError(
                "Expected JSON response, received: "
                f"{content_type}"
            )

        content = bytearray()

        for chunk in response.iter_content(
            chunk_size=65536
        ):

            content.extend(chunk)

            if len(content) > MAX_RESPONSE_BYTES:

                raise ValueError(
                    "API response exceeds size limit."
                )

        latency_ms = (
            perf_counter() - start_time
        ) * 1000

        payload = json.loads(content)

        if not isinstance(payload, dict):

            raise ValueError(
                "Expected a JSON object."
            )

        metadata = {

            "request_url": response.url,

            "http_status": response.status_code,

            "content_type": content_type,

            "response_size_bytes": len(content),

            "response_sha256": hashlib.sha256(
                content
            ).hexdigest(),

            "latency_ms": round(
                latency_ms, 3
            )
        }

    return payload, metadata


# ==========================================
# 3. ANALYZE RESPONSE STRUCTURE
# ==========================================

def analyze_response(payload):

    records = payload.get("results")

    if not isinstance(records, list):

        raise ValueError(
            "Expected a results list in API response."
        )

    if not all(
        isinstance(record, dict)
        for record in records
    ):

        raise ValueError(
            "Invalid complaint record structure."
        )

    field_counts = Counter()

    field_types = {}

    null_counts = Counter()

    component_counts = Counter()

    odi_numbers = []

    for record in records:

        for field, value in record.items():

            field_counts[field] += 1

            field_types.setdefault(
                field, set()
            ).add(
                type(value).__name__
            )

            if value is None:

                null_counts[field] += 1

        components = record.get("components")

        if isinstance(components, str):

            for component in components.split(","):

                component = component.strip()

                if component:

                    component_counts[component] += 1

        odi_number = record.get("odiNumber")

        if odi_number is not None:

            odi_numbers.append(
                str(odi_number)
            )

    field_statistics = {}

    for field in sorted(field_counts):

        field_statistics[field] = {

            "present_count": field_counts[field],

            "missing_count": (
                len(records) - field_counts[field]
            ),

            "null_count": null_counts[field],

            "observed_types": sorted(
                field_types[field]
            )
        }

    return {

        "top_level_fields": sorted(
            payload.keys()
        ),

        "reported_count": payload.get("count"),

        "actual_record_count": len(records),

        "unique_odi_numbers": len(
            set(odi_numbers)
        ),

        "missing_odi_numbers": (
            len(records) - len(odi_numbers)
        ),

        "repeated_odi_number_count": (
            len(odi_numbers)
            - len(set(odi_numbers))
        ),

        "complaint_fields": sorted(
            field_counts.keys()
        ),

        "field_statistics": field_statistics,

        "top_components": dict(
            component_counts.most_common(15)
        )
    }


# ==========================================
# 4. SAFE SAMPLE FOR INSPECTION
# ==========================================

def build_sample_records(payload, limit=3):

    allowed_fields = [

        "odiNumber",

        "manufacturer",

        "dateOfIncident",

        "dateComplaintFiled",

        "components",

        "crash",

        "fire",

        "numberOfInjuries",

        "numberOfDeaths"
    ]

    samples = []

    for record in payload["results"][:limit]:

        sample = {

            field: record[field]

            for field in allowed_fields

            if field in record
        }

        # Inspect summary length without saving
        # the original consumer narrative.

        summary = record.get("summary")

        sample["summary_present"] = (
            isinstance(summary, str)
            and bool(summary.strip())
        )

        sample["summary_length"] = (
            len(summary)
            if isinstance(summary, str)
            else None
        )

        # Inspect the nested vehicle structure.

        products = record.get("products")

        sample["products_type"] = (
            type(products).__name__
        )

        if isinstance(products, list):

            sample["product_fields"] = sorted({

                field

                for product in products

                if isinstance(product, dict)

                for field in product.keys()
            })

            sample["products"] = [

                {

                    key: product[key]

                    for key in [
                        "type",
                        "productType",
                        "make",
                        "model",
                        "modelYear"
                    ]

                    if key in product
                }

                for product in products

                if isinstance(product, dict)
            ]

        samples.append(sample)

    return samples


# ==========================================
# 5. SAVE EXPLORATION REPORT
# ==========================================

def save_report(report):

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_file = OUTPUT_FILE.with_suffix(
        ".json.tmp"
    )

    try:

        temporary_file.write_text(

            json.dumps(
                report,
                indent=4,
                ensure_ascii=False
            ),

            encoding="utf-8"
        )

        temporary_file.replace(
            OUTPUT_FILE
        )

    finally:

        temporary_file.unlink(
            missing_ok=True
        )


# ==========================================
# 6. MAIN
# ==========================================

def main():

    print("=" * 70)

    print("NHTSA PUBLIC API EXPLORATION")

    print("=" * 70)

    print(
        "Vehicle:",
        TEST_VEHICLE
    )

    try:

        payload, metadata = fetch_complaints(
            TEST_VEHICLE
        )

        analysis = analyze_response(
            payload
        )

        samples = build_sample_records(
            payload
        )

        report = {

            "explorer_version": "1.0.0",

            "source": "NHTSA",

            "jurisdiction": "United States",

            "source_type": "public_complaint",

            "retrieved_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "vehicle": TEST_VEHICLE,

            "request_metadata": metadata,

            "response_analysis": analysis,

            "sample_records": samples,

            "disclaimer": (
                "Publicly reported complaints "
                "are not verified root causes "
                "or regulatory compliance findings."
            )
        }

        save_report(report)

        print(
            "\nHTTP status:",
            metadata["http_status"]
        )

        print(
            "API latency:",
            metadata["latency_ms"],
            "ms"
        )

        print(
            "Response size:",
            metadata["response_size_bytes"],
            "bytes"
        )

        print(
            "Reported count:",
            analysis["reported_count"]
        )

        print(
            "Actual complaint records:",
            analysis["actual_record_count"]
        )

        print(
            "Unique ODI numbers:",
            analysis["unique_odi_numbers"]
        )

        print(
            "\nTOP-LEVEL FIELDS"
        )

        print(
            analysis["top_level_fields"]
        )

        print(
            "\nCOMPLAINT FIELD STATISTICS"
        )

        print(
            json.dumps(
                analysis["field_statistics"],
                indent=4
            )
        )

        print(
            "\nTOP COMPONENTS"
        )

        print(
            json.dumps(
                analysis["top_components"],
                indent=4
            )
        )

        print(
            "\nSAMPLE RECORDS"
        )

        print(
            json.dumps(
                samples,
                indent=4
            )
        )

        print(
            "\nReport saved:",
            OUTPUT_FILE
        )

        print(
            "\nAPI exploration successful."
        )

    except (
        requests.RequestException,
        ValueError,
        RuntimeError
    ) as error:

        print(
            "\nAPI exploration failed:",
            type(error).__name__,
            str(error)
        )

        raise SystemExit(1)


if __name__ == "__main__":

    main()
