import asyncio
from logging import getLogger
from time import perf_counter

from forgecode.model_gateway.base import ModelProvider
from forgecode.model_gateway.exceptions import ModelProviderError
from forgecode.model_gateway.schemas import (
    CompletionRequest,
    ModelRequest,
    ModelResponse,
)

logger = getLogger(__name__)


class ModelGateway:
    """Central entry point for all ForgeCode model inference."""

    def __init__(
        self,
        *,
        provider: ModelProvider,
        model_name: str,
        max_output_tokens: int = 2048,
        max_retries: int = 2,
        retry_base_delay_seconds: float = 0.5,
        retry_max_delay_seconds: float = 4.0,
    ) -> None:
        if max_output_tokens < 1:
            raise ValueError("max_output_tokens must be positive.")

        if max_retries < 0:
            raise ValueError("max_retries cannot be negative.")

        if retry_base_delay_seconds <= 0:
            raise ValueError("Retry base delay must be positive.")

        if retry_max_delay_seconds < retry_base_delay_seconds:
            raise ValueError("Maximum retry delay must be >= base retry delay.")

        self._provider = provider
        self._model_name = model_name
        self._max_output_tokens = max_output_tokens
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._retry_max_delay_seconds = retry_max_delay_seconds

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        """Generate a completion with retries and latency tracking."""

        requested_tokens = (
            request.max_tokens
            if request.max_tokens is not None
            else self._max_output_tokens
        )

        provider_request = ModelRequest(
            model=self._model_name,
            messages=request.messages,
            temperature=request.temperature,
            max_tokens=min(
                requested_tokens,
                self._max_output_tokens,
            ),
        )

        started_at = perf_counter()

        for attempt in range(self._max_retries + 1):
            try:
                response = await self._provider.complete(provider_request)

                latency_ms = (perf_counter() - started_at) * 1000

                result = response.model_copy(
                    update={"latency_ms": round(latency_ms, 2)}
                )

                logger.info(
                    "Model completion succeeded.",
                    extra={
                        "event": "model_completion_succeeded",
                        "model": result.model,
                        "latency_ms": result.latency_ms,
                        "prompt_tokens": result.prompt_tokens,
                        "completion_tokens": result.completion_tokens,
                        "attempt": attempt + 1,
                    },
                )

                return result

            except ModelProviderError as exc:
                if not exc.transient or attempt >= self._max_retries:
                    logger.error(
                        "Model completion failed.",
                        extra={
                            "event": "model_completion_failed",
                            "model": self._model_name,
                            "attempt": attempt + 1,
                            "error_code": exc.code,
                        },
                    )
                    raise

                delay = min(
                    self._retry_base_delay_seconds * (2**attempt),
                    self._retry_max_delay_seconds,
                )

                logger.warning(
                    "Retrying model completion.",
                    extra={
                        "event": "model_completion_retry",
                        "model": self._model_name,
                        "attempt": attempt + 1,
                        "retry_delay_seconds": delay,
                    },
                )

                await asyncio.sleep(delay)

        raise RuntimeError("Unreachable model gateway state.")

    async def close(self) -> None:
        """Release provider resources."""

        await self._provider.close()
