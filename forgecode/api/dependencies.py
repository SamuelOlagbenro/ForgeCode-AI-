from fastapi import Request

from forgecode.core.config import Settings
from forgecode.model_gateway.gateway import ModelGateway


def get_settings(request: Request) -> Settings:
    """Retrieve application settings from app state."""

    return request.app.state.settings


def get_model_gateway(request: Request) -> ModelGateway:
    """Retrieve the configured model gateway from app state."""

    return request.app.state.model_gateway
