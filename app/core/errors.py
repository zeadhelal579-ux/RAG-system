"""Map expected V1 failures to a stable REST and SSE error envelope."""

from typing import Any

ERRORS = {
    "INVALID_CREDENTIALS": (401, "Invalid email or password."),
    "UNAUTHENTICATED": (401, "An active bearer session is required."),
    "TOKEN_EXPIRED": (401, "The access token expired."),
    "FORBIDDEN": (403, "The required permission is missing."),
    "NOT_FOUND": (404, "The resource was not found."),
    "STATE_CONFLICT": (409, "The document state or review revision changed."),
    "DUPLICATE_DOCUMENT": (409, "This file has already been uploaded."),
    "FILE_TOO_LARGE": (413, "The upload exceeds the size limit."),
    "UNSUPPORTED_FILE_TYPE": (415, "The file type is unsupported."),
    "VALIDATION_FAILED": (422, "One or more input fields are invalid."),
    "APPROVAL_BLOCKED": (422, "Resolve blocking checks and acknowledge the remaining warnings."),
    "RATE_LIMITED": (429, "The request rate exceeded the limit."),
    "LLM_UNAVAILABLE": (503, "The language model is currently unavailable."),
    "INTERNAL_ERROR": (500, "The request could not be completed."),
}


class Problem(Exception):
    def __init__(self, code: str, details: Any = None, *, retry_after: int | None = None):
        super().__init__(code)
        self.code = code
        self.status, self.message = ERRORS[code]
        self.details = details
        self.retry_after = retry_after

    def envelope(self, request_id: str) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
                "request_id": request_id,
            }
        }
