"""Shared request dependencies and the success envelope."""

from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import Depends, Request

from app.core.errors import AppError
from app.core.request_context import get_request_id
from app.core.security import SESSION_COOKIE, session_id
from app.core.versions import library_versions
from app.schemas.common import ApiResponse, ApiWarning, ErrorResponse, Meta
from app.services.container import Services

ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 413, 415, 422, 429, 500)
}


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def require_session(request: Request, services: ServicesDep) -> str:
    found = session_id(request.cookies.get(SESSION_COOKIE))
    if found is None or not services.repository.session_exists(found):
        raise AppError("SESSION_REQUIRED", "Start a session first (POST /api/session).", 401)
    return found


SessionDep = Annotated[str, Depends(require_session)]


def ok[DataT](request: Request, data: DataT, warnings: Sequence[object] = ()) -> ApiResponse[DataT]:
    return ApiResponse[DataT](
        data=data,
        warnings=[ApiWarning.model_validate(w, from_attributes=True) for w in warnings],
        meta=Meta(request_id=get_request_id(request), versions=library_versions()),
    )
