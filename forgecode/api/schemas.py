from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Standard application health response."""

    service: str

    status: Literal["ok", "ready"]

    version: str

    checks: dict[str, Literal["ok", "failed"]] = Field(default_factory=dict)
