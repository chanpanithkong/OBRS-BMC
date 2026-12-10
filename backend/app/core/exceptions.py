from typing import Any
from fastapi import HTTPException


class ApiException(HTTPException):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(
            status_code=status_code,
            detail={
                "code": code,
                "message": message,
                "details": self.details,
            },
        )


def bad_request(code: str, message: str, details: dict[str, Any] | None = None) -> ApiException:
    return ApiException(400, code, message, details)


def unauthorized(code: str = "UNAUTHORIZED", message: str = "Authentication required") -> ApiException:
    return ApiException(401, code, message)


def forbidden(code: str = "FORBIDDEN", message: str = "Insufficient permissions") -> ApiException:
    return ApiException(403, code, message)


def not_found(code: str = "NOT_FOUND", message: str = "Requested resource was not found") -> ApiException:
    return ApiException(404, code, message)


def conflict(code: str, message: str, details: dict[str, Any] | None = None) -> ApiException:
    return ApiException(409, code, message, details)


def unprocessable(code: str, message: str, details: dict[str, Any] | None = None) -> ApiException:
    return ApiException(422, code, message, details)


def too_many_requests(code: str = "RATE_LIMITED", message: str = "Rate limit exceeded") -> ApiException:
    return ApiException(429, code, message)
