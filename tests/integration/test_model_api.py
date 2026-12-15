from fastapi.testclient import TestClient

from forgecode.api.dependencies import get_model_gateway
from forgecode.api.main import create_app
from forgecode.core.config import Settings
from forgecode.model_gateway.schemas import (
    CompletionRequest,
    ModelResponse,
)


class FakeGateway:
    """Fake model gateway for API integration tests."""

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:

        return ModelResponse(
            content="print('Hello, ForgeCode!')",
            model="test-model",
            prompt_tokens=10,
            completion_tokens=8,
            total_tokens=18,
            latency_ms=12.5,
        )

    async def close(self) -> None:
        pass


def test_chat_completion_endpoint(
    tmp_path,
    monkeypatch,
) -> None:

    monkeypatch.chdir(tmp_path)

    settings = Settings(
        environment="testing",
        workspace_root=tmp_path / "workspace",
    )

    app = create_app(settings)

    app.dependency_overrides[get_model_gateway] = lambda: FakeGateway()

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/chat/completions",
            json={
                "messages": [
                    {
                        "role": "user",
                        "content": "Write hello world in Python.",
                    }
                ],
                "temperature": 0.2,
                "max_tokens": 512,
            },
        )

    assert response.status_code == 200

    assert response.json()["content"] == ("print('Hello, ForgeCode!')")

    assert response.json()["model"] == "test-model"

    assert response.json()["total_tokens"] == 18

    assert response.json()["latency_ms"] == 12.5

    app.dependency_overrides.clear()


def test_chat_completion_rejects_invalid_request(
    tmp_path,
    monkeypatch,
) -> None:

    monkeypatch.chdir(tmp_path)

    settings = Settings(
        environment="testing",
        workspace_root=tmp_path / "workspace",
    )

    app = create_app(settings)

    app.dependency_overrides[get_model_gateway] = lambda: FakeGateway()

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/chat/completions",
            json={
                "messages": [],
            },
        )

    assert response.status_code == 422

    app.dependency_overrides.clear()
