"""FastAPI application factory."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__
from app.api.deps import ERRORS
from app.api.routes import analysis, datasets, experiments, health, session
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.request_context import RequestContextMiddleware
from app.core.security import GuardMiddleware
from app.services.container import Services, build_services

SWEEP_INTERVAL_SECONDS = 600

logger = logging.getLogger("clusterverse")


async def _expire_datasets(services: Services) -> None:
    while True:
        try:
            if removed := await asyncio.to_thread(services.datasets.sweep):
                logger.info("Deleted %d expired dataset(s)", removed)
        except Exception:
            logger.exception("Dataset expiry failed")
        await asyncio.sleep(SWEEP_INTERVAL_SECONDS)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        services = build_services(settings)
        app.state.services = services
        services.jobs.start()
        sweeper = asyncio.create_task(_expire_datasets(services))
        try:
            yield
        finally:
            sweeper.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await sweeper
            services.close()

    app = FastAPI(
        title="ClusterVerse API",
        version=__version__,
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
        responses=ERRORS,
        lifespan=lifespan,
    )
    # Middleware added last runs first.
    app.add_middleware(GZipMiddleware, minimum_size=2048)
    app.add_middleware(
        GuardMiddleware,
        allowed_origins=settings.allowed_origins,
        max_upload_bytes=settings.limits.max_upload_bytes,
    )
    # Host allow-list guards a local server against DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)
    for module in (health, session, datasets, analysis, experiments):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
