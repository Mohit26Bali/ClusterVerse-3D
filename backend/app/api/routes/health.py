import platform

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import __version__
from app.core.request_context import get_request_id
from app.core.versions import library_versions
from app.schemas.common import ApiResponse, Meta

router = APIRouter(tags=["health"])


class HealthData(BaseModel):
    status: str
    app_version: str
    python_version: str


@router.get("/health", operation_id="getHealth")
def get_health(request: Request) -> ApiResponse[HealthData]:
    return ApiResponse(
        data=HealthData(
            status="ok", app_version=__version__, python_version=platform.python_version()
        ),
        warnings=[],
        meta=Meta(request_id=get_request_id(request), versions=library_versions()),
    )
