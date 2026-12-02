"""Domain errors for the unified platform API."""
from __future__ import annotations


class PlatformError(Exception):
    code = "platform_error"
    status_code = 400

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class PlatformNotFound(PlatformError):
    code = "not_found"
    status_code = 404


class PlatformConflict(PlatformError):
    code = "conflict"
    status_code = 409


class PlatformInvalid(PlatformError):
    code = "invalid_request"
    status_code = 422


class PlatformForbidden(PlatformError):
    code = "forbidden"
    status_code = 403


class CapabilityDisabled(PlatformError):
    code = "capability_disabled"
    status_code = 403
