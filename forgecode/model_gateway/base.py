from typing import Protocol

from forgecode.model_gateway.schemas import ModelRequest, ModelResponse


class ModelProvider(Protocol):
    """Contract that every ForgeCode model provider must implement."""

    async def complete(
        self,
        request: ModelRequest,
    ) -> ModelResponse:
        """Generate a completion from the configured model."""
        ...

    async def close(self) -> None:
        """Release provider resources."""
        ...
