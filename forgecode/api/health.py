from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from forgecode import __version__
from forgecode.api.dependencies import get_settings
from forgecode.api.schemas import HealthResponse
from forgecode.core.config import Settings
from forgecode.core.health import is_workspace_writable

router = APIRouter(tags=["Health"])


@router.get(
    "/health/live",
    response_model=HealthResponse,
)
def liveness(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Determine whether the application process is alive."""

    return HealthResponse(
        service=settings.app_name,
        status="ok",
        version=__version__,
    )


@router.get(
    "/health/ready",
    response_model=HealthResponse,
)
def readiness(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Determine whether essential application resources are ready."""

    workspace_ready = is_workspace_writable(settings.resolved_workspace_root)

    if not workspace_ready:
        raise HTTPException(
            status_code=503,
            detail="Application workspace is unavailable.",
        )

    return HealthResponse(
        service=settings.app_name,
        status="ready",
        version=__version__,
        checks={
            "workspace": "ok",
        },
    )
