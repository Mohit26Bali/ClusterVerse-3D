from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.api.deps import ServicesDep, SessionDep, ok
from app.core.security import SESSION_COOKIE, new_token, session_id
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/session", tags=["session"])

ONE_YEAR = 365 * 24 * 3600


class SessionData(BaseModel):
    created: bool
    dataset_ttl_hours: int
    limits: dict[str, int]


@router.post("", operation_id="startSession")
def start_session(
    request: Request, response: Response, services: ServicesDep
) -> ApiResponse[SessionData]:
    """Return the current session, or create one and set its cookie."""
    existing = session_id(request.cookies.get(SESSION_COOKIE))
    created = existing is None or not services.repository.session_exists(existing)
    if created:
        token = new_token()
        new = session_id(token)
        assert new is not None
        services.create_session(new)
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=ONE_YEAR,
            path="/api",
            httponly=True,
            samesite="strict",
            secure=services.settings.cookie_secure,
        )
    settings = services.settings
    return ok(
        request,
        SessionData(
            created=created,
            dataset_ttl_hours=settings.dataset_ttl_hours,
            limits=settings.limits.model_dump(),
        ),
    )


@router.delete("", status_code=204, operation_id="deleteSession")
def delete_session(services: ServicesDep, session: SessionDep) -> Response:
    """Delete every dataset, job and experiment of this session."""
    services.delete_session(session)
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/api")
    return response
