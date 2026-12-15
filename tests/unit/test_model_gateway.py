import asyncio

from forgecode.model_gateway.exceptions import ModelProviderError
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import (
    ChatMessage,
    CompletionRequest,
    ModelRequest,
    ModelResponse,
)


class FakeProvider:
    """A predictable provider for gateway unit tests."""

    def __init__(self) -> None:
        self.calls = 0
        self.last_request: ModelRequest | None = None

    async def complete(self, request: ModelRequest) -> ModelResponse:
        self.calls += 1
        self.last_request = request

        return ModelResponse(
            content="print('Hello, ForgeCode!')",
            model=request.model,
            prompt_tokens=10,
            completion_tokens=8,
            total_tokens=18,
        )

    async def close(self) -> None:
        pass


def test_gateway_returns_model_response() -> None:
    async def run_test() -> None:
        provider = FakeProvider()

        gateway = ModelGateway(
            provider=provider,
            model_name="Qwen/Qwen2.5-Coder-3B-Instruct",
        )

        request = CompletionRequest(
            messages=[
                ChatMessage(role="user", content="Write a Python hello world program.")
            ]
        )

        response = await gateway.complete(request)

        assert response.content == "print('Hello, ForgeCode!')"
        assert response.model == "Qwen/Qwen2.5-Coder-3B-Instruct"
        assert response.total_tokens == 18
        assert response.latency_ms >= 0
        assert provider.calls == 1

    asyncio.run(run_test())


def test_gateway_enforces_max_output_tokens() -> None:
    async def run_test() -> None:
        provider = FakeProvider()

        gateway = ModelGateway(
            provider=provider,
            model_name="test-model",
            max_output_tokens=512,
        )

        request = CompletionRequest(
            messages=[ChatMessage(role="user", content="Generate code.")],
            max_tokens=4096,
        )

        await gateway.complete(request)

        assert provider.last_request is not None
        assert provider.last_request.max_tokens == 512

    asyncio.run(run_test())


def test_gateway_retries_transient_provider_errors(
    monkeypatch,
) -> None:
    async def run_test() -> None:
        provider = FakeProvider()

        original_complete = provider.complete

        async def fail_once(
            request: ModelRequest,
        ) -> ModelResponse:
            if provider.calls == 0:
                provider.calls += 1
                raise ModelProviderError(
                    "Temporary provider failure.",
                    transient=True,
                )

            return await original_complete(request)

        async def no_wait(_: float) -> None:
            pass

        provider.complete = fail_once  # type: ignore[method-assign]

        monkeypatch.setattr(
            "forgecode.model_gateway.gateway.asyncio.sleep",
            no_wait,
        )

        gateway = ModelGateway(
            provider=provider,
            model_name="test-model",
            max_retries=2,
        )

        request = CompletionRequest(
            messages=[ChatMessage(role="user", content="Test retry behavior.")]
        )

        response = await gateway.complete(request)

        assert response.content == "print('Hello, ForgeCode!')"
        assert provider.calls == 2

    asyncio.run(run_test())


def test_gateway_does_not_retry_permanent_errors() -> None:
    async def run_test() -> None:
        provider = FakeProvider()

        async def fail_permanently(
            request: ModelRequest,
        ) -> ModelResponse:
            provider.calls += 1
            raise ModelProviderError(
                "Invalid model request.",
                transient=False,
            )

        provider.complete = fail_permanently  # type: ignore[method-assign]

        gateway = ModelGateway(
            provider=provider,
            model_name="test-model",
            max_retries=2,
        )

        request = CompletionRequest(
            messages=[ChatMessage(role="user", content="Test permanent failure.")]
        )

        try:
            await gateway.complete(request)
        except ModelProviderError as exc:
            assert exc.transient is False
        else:
            raise AssertionError("Expected ModelProviderError.")

        assert provider.calls == 1

    asyncio.run(run_test())
