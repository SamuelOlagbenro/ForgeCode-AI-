from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ExecutionRequest(BaseModel):
    """Validated request for isolated command execution."""

    model_config = ConfigDict(extra="forbid")

    command: list[str] = Field(
        min_length=1,
        max_length=64,
        description="Command and arguments. Shell execution is not supported.",
    )

    working_directory: str = Field(
        default=".",
        min_length=1,
        max_length=512,
    )

    timeout_seconds: int = Field(
        default=60,
        ge=1,
        le=300,
    )

    memory_limit_mb: int = Field(
        default=512,
        ge=128,
        le=2048,
    )

    cpu_limit: float = Field(
        default=1.0,
        gt=0,
        le=2.0,
    )

    max_output_bytes: int = Field(
        default=65536,
        ge=1024,
        le=1048576,
    )


class ExecutionResult(BaseModel):
    """Structured result returned by the execution runtime."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "succeeded",
        "failed",
        "timed_out",
        "rejected",
        "unavailable",
    ]

    exit_code: int | None = None

    stdout: str = ""

    stderr: str = ""

    duration_seconds: float = Field(
        default=0.0,
        ge=0,
    )

    output_truncated: bool = False

    command: list[str] = Field(default_factory=list)
