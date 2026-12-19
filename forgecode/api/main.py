from contextlib import asynccontextmanager
from logging import getLogger
from uuid import uuid4

from fastapi import FastAPI, Request
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from forgecode import __version__
from forgecode.agent.graph import create_agent_graph
from forgecode.api.agent import router as agent_router
from forgecode.api.exception_handlers import (
    forgecode_exception_handler,
)
from forgecode.api.health import router as health_router
from forgecode.api.model import router as model_router
from forgecode.api.workspace import router as workspace_router
from forgecode.core.config import Settings
from forgecode.core.exceptions import ForgeCodeError
from forgecode.core.logging import configure_logging
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.openai_provider import (
    OpenAICompatibleProvider,
)

logger = getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the ForgeCode application."""

    app_settings = settings or Settings()

    configure_logging(app_settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        """Manage application startup and shutdown."""

        workspace = app_settings.resolved_workspace_root
        workspace.mkdir(parents=True, exist_ok=True)

        provider = OpenAICompatibleProvider(
            base_url=app_settings.model_base_url,
            api_key=app_settings.model_api_key.get_secret_value(),
            timeout_seconds=app_settings.model_timeout_seconds,
        )

        gateway = ModelGateway(
            provider=provider,
            model_name=app_settings.active_model_name,
            max_output_tokens=app_settings.max_output_tokens,
            max_retries=app_settings.model_max_retries,
            retry_base_delay_seconds=(
                app_settings.model_retry_base_delay_seconds
            ),
            retry_max_delay_seconds=(
                app_settings.model_retry_max_delay_seconds
            ),
        )

        # Initialize the model gateway for the chat API.
        application.state.model_gateway = gateway

        # Initialize ForgeAgent with the configured workspace.
        application.state.agent_graph = create_agent_graph(
            gateway,
            workspace_root=workspace,
        )

        logger.info(
            "Application startup completed.",
            extra={
                "event": "application_started",
                "workspace": str(workspace),
                "model_variant": app_settings.model_variant,
                "model_name": app_settings.active_model_name,
            },
        )

        try:
            yield
        finally:
            await gateway.close()

            logger.info(
                "Application shutdown completed.",
                extra={"event": "application_stopped"},
            )

    app = FastAPI(
        title=app_settings.app_name,
        version=__version__,
        description="Autonomous AI software engineering agent.",
        docs_url=(
            None
            if app_settings.environment == "production"
            else "/docs"
        ),
        redoc_url=(
            None
            if app_settings.environment == "production"
            else "/redoc"
        ),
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

    api_prefix = app_settings.api_prefix.rstrip("/")

    app.include_router(
        model_router,
        prefix=api_prefix,
    )

    app.include_router(
        agent_router,
        prefix=api_prefix,
    )

    app.include_router(
        workspace_router,
        prefix=api_prefix,
    )

    return app


app = create_app()
