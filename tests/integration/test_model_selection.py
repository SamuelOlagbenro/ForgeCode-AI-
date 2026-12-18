from fastapi.testclient import TestClient

from forgecode.api.main import create_app
from forgecode.core.config import ModelVariant, Settings
from forgecode.model_gateway.schemas import ModelRequest, ModelResponse


def verify_model_selection(
    tmp_path,
    monkeypatch,
    variant: ModelVariant,
    expected_model: str,
) -> None:
    """Verify that application startup selects the requested model."""

    selected_models: list[str] = []

    class FakeProvider:
        def __init__(
            self,
            *,
            base_url: str,
            api_key: str,
            timeout_seconds: float,
        ) -> None:
            pass

        async def complete(
            self,
            request: ModelRequest,
        ) -> ModelResponse:
            selected_models.append(request.model)

            return ModelResponse(
                content="print('ForgeCode model selection verified')",
                model=request.model,
                prompt_tokens=10,
                completion_tokens=8,
                total_tokens=18,
                latency_ms=10.0,
            )

        async def close(self) -> None:
            pass

    monkeypatch.setattr(
        "forgecode.api.main.OpenAICompatibleProvider",
        FakeProvider,
    )

    settings = Settings(
        environment="testing",
        workspace_root=tmp_path / "workspace",
        model_variant=variant,
        model_name="Qwen/Qwen2.5-Coder-3B-Instruct",
        model_v2_name="forgecode-v2",
    )

    app = create_app(settings)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/chat/completions",
            json={
                "messages": [
                    {
                        "role": "user",
                        "content": "Write a Python hello world program.",
                    }
                ],
                "temperature": 0.2,
                "max_tokens": 128,
            },
        )

    assert response.status_code == 200
    assert response.json()["model"] == expected_model
    assert selected_models == [expected_model]


def test_gateway_selects_base_model(tmp_path, monkeypatch) -> None:
    verify_model_selection(
        tmp_path,
        monkeypatch,
        variant="base",
        expected_model="Qwen/Qwen2.5-Coder-3B-Instruct",
    )


def test_gateway_selects_forgecode_v2(tmp_path, monkeypatch) -> None:
    verify_model_selection(
        tmp_path,
        monkeypatch,
        variant="forgecode_v2",
        expected_model="forgecode-v2",
    )
