"""Application domain exceptions mapped to standardized API error responses."""

from typing import Any


class AppException(Exception):
    """Base application error serialized into APIErrorResponse."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details
        self.headers = headers
