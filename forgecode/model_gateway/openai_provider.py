from typing import cast

from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    RateLimitError,
)
from openai.types.chat import ChatCompletionMessageParam

from forgecode.model_gateway.exceptions import (
    ModelProviderError,
    ModelResponseError,
)
from forgecode.model_gateway.schemas import ModelRequest, ModelResponse


class OpenAICompatibleProvider:
    """Provider for OpenAI-compatible chat completion APIs."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_seconds: float = 60.0,
    ) -> None:
        self._client = AsyncOpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=0,
        )

    async def complete(
        self,
        request: ModelRequest,
    ) -> ModelResponse:
        """Send a completion request to the inference provider."""

        messages = cast(
            list[ChatCompletionMessageParam],
            [
                {
                    "role": message.role,
                    "content": message.content,
                }
                for message in request.messages
            ],
        )

        try:
            response = await self._client.chat.completions.create(
                model=request.model,
                messages=messages,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            )

        except APITimeoutError as exc:
            raise ModelProviderError(
                "The model provider timed out.",
                transient=True,
            ) from exc

        except APIConnectionError as exc:
            raise ModelProviderError(
                "Could not connect to the model provider.",
                transient=True,
            ) from exc

        except RateLimitError as exc:
            raise ModelProviderError(
                "The model provider rate limit was reached.",
                transient=True,
            ) from exc

        except APIStatusError as exc:
            transient = (
                exc.status_code in {408, 409, 425, 429} or exc.status_code >= 500
            )

            raise ModelProviderError(
                f"Model provider returned HTTP {exc.status_code}.",
                transient=transient,
            ) from exc

        except APIError as exc:
            raise ModelProviderError(
                "An unexpected model provider error occurred."
            ) from exc

        if not response.choices:
            raise ModelResponseError(
                "The model provider returned no completion choices."
            )

        content = response.choices[0].message.content

        if not isinstance(content, str) or not content.strip():
            raise ModelResponseError("The model provider returned an empty response.")

        usage = response.usage

        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        total_tokens = (
            usage.total_tokens if usage else prompt_tokens + completion_tokens
        )

        return ModelResponse(
            content=content,
            model=response.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    async def close(self) -> None:
        """Close the underlying asynchronous HTTP client."""

        await self._client.close()
