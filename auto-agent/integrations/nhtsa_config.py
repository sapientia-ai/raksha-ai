
"""
Configuration for the NHTSA public API client.
"""

from pathlib import Path


PROJECT_ROOT = Path(
    __file__
).resolve().parents[1]

NHTSA_API_URL = (
    "https://api.nhtsa.gov"
    "/complaints/complaintsByVehicle"
)

NHTSA_ALLOWED_HOST = "api.nhtsa.gov"

CONNECT_TIMEOUT = 10

READ_TIMEOUT = 30

MAX_ATTEMPTS = 3

BACKOFF_FACTOR = 1.0

MAX_RETRY_DELAY = 10.0

MAX_RESPONSE_BYTES = 20 * 1024 * 1024

RETRYABLE_HTTP_STATUS = {

    429,

    500,

    502,

    503,

    504
}

USER_AGENT = (
    "Automotive-Investigation-"
    "Academic-Capstone/1.0"
)

EVALUATION_DIR = (
    PROJECT_ROOT / "data" / "evaluation"
)
