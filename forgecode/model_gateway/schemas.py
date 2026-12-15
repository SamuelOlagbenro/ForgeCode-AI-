from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatMessage(BaseModel):
    """A single message in a chat completion request."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["system", "user", "assistant"]

    content: str = Field(
        min_length=1,
        max_length=100_000,
    )


class CompletionRequest(BaseModel):
    """Validated input for a model completion."""

    model_config = ConfigDict(extra="forbid")

    messages: list[ChatMessage] = Field(
        min_length=1,
        max_length=100,
    )

    temperature: float = Field(
        default=0.2,
        ge=0.0,
        le=2.0,
    )

    max_tokens: int | None = Field(
        default=None,
        ge=1,
        le=32768,
    )


class ModelRequest(BaseModel):
    """Provider-level model request."""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1)

    messages: list[ChatMessage]

    temperature: float = Field(
        ge=0.0,
        le=2.0,
    )

    max_tokens: int = Field(
        ge=1,
        le=32768,
    )


class ModelResponse(BaseModel):
    """Standardized model response."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1)

    model: str

    prompt_tokens: int = Field(default=0, ge=0)

    completion_tokens: int = Field(default=0, ge=0)

    total_tokens: int = Field(default=0, ge=0)

    latency_ms: float = Field(default=0.0, ge=0.0)
