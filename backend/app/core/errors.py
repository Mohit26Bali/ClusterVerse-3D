"""One error shape for every failure. Exception details never reach the client."""

import logging
from collections.abc import Sequence

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_context import REQUEST_ID_HEADER, get_request_id
from app.ml.common import MLError
from app.schemas.common import ErrorBody, ErrorDetail, ErrorResponse

logger = logging.getLogger("clusterverse.errors")

HTTP_ERROR_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "PAYLOAD_TOO_LARGE"}
# Data problems default to 422; these have a more specific status.
ML_ERROR_STATUS = {"FILE_TOO_LARGE": 413, "NOT_CSV": 415, "NOT_EXCEL": 415}


class AppError(Exception):
    """An expected failure with a message that is safe to show to the user."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 422,
        details: Sequence[ErrorDetail] = (),
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = list(details)


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: Sequence[ErrorDetail] = (),
) -> JSONResponse:
    request_id = get_request_id(request)
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=list(details)),
        request_id=request_id,
    )
    return JSONResponse(body.model_dump(), status_code, headers={REQUEST_ID_HEADER: request_id})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return error_response(request, exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(MLError)
    async def handle_ml_error(request: Request, exc: MLError) -> JSONResponse:
        details = [ErrorDetail(field=exc.field, message=exc.message)] if exc.field else []
        status = ML_ERROR_STATUS.get(exc.code, 422)
        return error_response(request, status, exc.code, exc.message, details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Submitted values are deliberately not echoed back.
        details = [
            ErrorDetail(field=".".join(str(part) for part in err["loc"]), message=err["msg"])
            for err in exc.errors()
        ]
        return error_response(
            request, 422, "VALIDATION_ERROR", "The request is not valid.", details
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
        return error_response(request, exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled error [%s]", get_request_id(request), exc_info=exc)
        return error_response(request, 500, "INTERNAL_ERROR", "Something went wrong on the server.")
