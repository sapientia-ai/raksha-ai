
"""
Controlled exceptions for NHTSA integration.
"""


class NHTSAError(Exception):

    def __init__(
        self,
        message: str,
        error_code: str,
        retryable: bool = False,
        http_status: int | None = None
    ):

        super().__init__(message)

        self.error_code = error_code

        self.retryable = retryable

        self.http_status = http_status

    def to_dict(self) -> dict:

        return {

            "error_code": self.error_code,

            "error_message": str(self),

            "retryable": self.retryable,

            "http_status": self.http_status
        }


class NHTSAConnectionError(NHTSAError):

    pass


class NHTSAHTTPError(NHTSAError):

    pass


class NHTSAResponseError(NHTSAError):

    pass


class NHTSASecurityError(NHTSAError):

    pass
