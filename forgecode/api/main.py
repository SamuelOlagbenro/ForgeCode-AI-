from contextlib import asynccontextmanager
from logging import getLogger
from uuid import uuid4

from fastapi import FastAPI, Request
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from forgecode import __version__
from forgecode.api.exception_handlers import (
    forgecode_exception_handler,
)
from forgecode.api.health import router as health_router
from forgecode.core.config import Settings
from forgecode.core.exceptions import ForgeCodeError
from forgecode.core.logging import configure_logging

logger = getLogger(__name__)


def create_app(
    settings: Settings | None = None,
) -> FastAPI:
    """Create and configure a ForgeCode application instance."""

    app_settings = settings or Settings()

    configure_logging(app_settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        """Manage application startup and shutdown."""

        workspace = app_settings.resolved_workspace_root

        workspace.mkdir(
            parents=True,
            exist_ok=True,
        )

        logger.info(
            "Application startup completed.",
            extra={
                "event": "application_started",
                "workspace": str(workspace),
            },
        )

        yield

        logger.info(
            "Application shutdown completed.",
            extra={
                "event": "application_stopped",
            },
        )

    app = FastAPI(
        title=app_settings.app_name,
        version=__version__,
        description=("Autonomous AI software engineering agent."),
        docs_url=(None if app_settings.environment == "production" else "/docs"),
        redoc_url=(None if app_settings.environment == "production" else "/redoc"),
        lifespan=lifespan,
    )

    app.state.settings = app_settings

    app.add_exception_handler(
        ForgeCodeError,
        forgecode_exception_handler,
    )

    @app.middleware("http")
    async def request_id_middleware(
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:

        request_id = uuid4().hex

        request.state.request_id = request_id

        response = await call_next(request)

        response.headers[app_settings.request_id_header] = request_id

        return response

    app.include_router(health_router)

    return app


app = create_app()
