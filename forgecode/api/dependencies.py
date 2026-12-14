from fastapi import Request

from forgecode.core.config import Settings


def get_settings(request: Request) -> Settings:
    """Retrieve application settings from app state."""

    return request.app.state.settings
