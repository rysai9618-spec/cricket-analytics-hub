"""Error messages never include underlying exception text or raw query input."""
from fastapi import Request
from fastapi.responses import JSONResponse

from .schemas import ErrorBody, ErrorDetail, ErrorResponse


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str, *, retryable=False):
        self.status, self.code, self.message = status, code, message
        self.retryable = retryable
        super().__init__(message)


def error_response(request: Request, status: int, code: str, message: str,
                   *, retryable=False, details: list[ErrorDetail] | None = None):
    body = ErrorResponse(error=ErrorBody(
        code=code, message=message, request_id=request.state.request_id,
        retryable=retryable, details=details or []))
    return JSONResponse(status_code=status, content=body.model_dump(mode="json"))
