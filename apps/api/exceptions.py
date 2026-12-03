"""Domain exceptions and centralized JSON error handlers without internal leaks."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("market_intelligence.api")


class APIError(Exception):
    """Base domain exception mapped to a sanitized JSON error payload."""

    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message


class InvalidRequestError(APIError):
    """Raised when query or path parameters fail business validation."""

    def __init__(self, message: str, error_code: str = "invalid_request") -> None:
        super().__init__(status_code=400, error_code=error_code, message=message)


class ResourceNotFoundError(APIError):
    """Raised when a requested ticker or dataset slice does not exist."""

    def __init__(self, message: str, error_code: str = "not_found") -> None:
        super().__init__(status_code=404, error_code=error_code, message=message)


class StorageUnavailableError(APIError):
    """Raised when local DuckDB or Parquet analytical storage is inaccessible."""

    def __init__(
        self,
        message: str = "Analytical market storage is currently unavailable.",
        error_code: str = "storage_unavailable",
    ) -> None:
        super().__init__(status_code=503, error_code=error_code, message=message)


def _error_payload(
    *,
    request: Request,
    error_code: str,
    message: str,
    details: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    request_id = getattr(request.state, "request_id", None)
    payload: dict[str, object] = {
        "error": error_code,
        "message": message,
        "timestamp": datetime.now(tz=UTC).isoformat(),
        "path": request.url.path,
    }
    if request_id:
        payload["request_id"] = request_id
    if details is not None:
        payload["details"] = details
    return payload


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized JSON exception handlers to the FastAPI application."""

    @app.exception_handler(APIError)
    async def handle_api_error(request: Request, exc: APIError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                request=request,
                error_code=exc.error_code,
                message=exc.message,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        sanitized = [
            {
                "loc": list(err.get("loc", [])),
                "msg": str(err.get("msg", "Invalid parameter")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                request=request,
                error_code="validation_error",
                message="Request parameter validation failed.",
                details=sanitized,
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                request=request,
                error_code="http_error",
                message=str(exc.detail),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        logger.exception(
            "Unhandled API exception [request_id=%s]: %s", request_id, type(exc).__name__
        )
        return JSONResponse(
            status_code=500,
            content=_error_payload(
                request=request,
                error_code="internal_server_error",
                message="An unexpected internal error occurred.",
            ),
        )
