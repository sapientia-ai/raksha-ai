
"""
Live verification of the reusable NHTSA client.

Only execution metadata is persisted.
Raw consumer narratives are not saved.
"""

import json

from integrations.nhtsa_client import (
    NHTSAClient
)

from integrations.nhtsa_config import (
    EVALUATION_DIR
)

from integrations.nhtsa_exceptions import (
    NHTSAError
)


OUTPUT_FILE = (
    EVALUATION_DIR
    / "nhtsa_client_live_report.json"
)


TEST_REQUEST = {

    "make": "Nissan",

    "model": "Rogue",

    "model_year": 2019
}


def main():

    print("=" * 70)

    print("NHTSA REUSABLE CLIENT - LIVE TEST")

    print("=" * 70)

    try:

        with NHTSAClient() as client:

            result = client.fetch_complaints(
                TEST_REQUEST
            )

            report = result.metadata()

            report["record_accounting_valid"] = (

                result.api_record_count

                == (

                    result.valid_record_count

                    + result.invalid_record_count

                    + result.duplicate_record_count
                )
            )

            report["vin_field_excluded"] = all(

                "vin" not in record.model_dump()

                for record in result.records
            )

            report["acceptance_passed"] = (

                result.http_status == 200

                and result.valid_record_count > 0

                and result.invalid_record_count == 0

                and result.duplicate_record_count == 0

                and report["record_accounting_valid"]

                and report["vin_field_excluded"]
            )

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
                    indent=4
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

        print(
            json.dumps(
                report,
                indent=4
            )
        )

        print(
            "\nReport saved:",
            OUTPUT_FILE
        )

        if not report["acceptance_passed"]:

            raise SystemExit(1)

    except NHTSAError as error:

        print(
            json.dumps(
                error.to_dict(),
                indent=4
            )
        )

        raise SystemExit(1)


if __name__ == "__main__":

    main()
