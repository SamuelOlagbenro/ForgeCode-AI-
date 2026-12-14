from fastapi.testclient import TestClient

from forgecode.api.main import create_app
from forgecode.core.config import Settings


def test_health_endpoints(tmp_path, monkeypatch):
    """Verify application health endpoints."""

    # Prevent a local .env file from affecting this test.
    monkeypatch.chdir(tmp_path)

    settings = Settings(
        environment="testing",
        workspace_root=tmp_path / "workspace",
    )

    app = create_app(settings)

    with TestClient(app) as client:
        live_response = client.get("/health/live")

        assert live_response.status_code == 200
        assert live_response.json()["status"] == "ok"

        ready_response = client.get("/health/ready")

        assert ready_response.status_code == 200
        assert ready_response.json()["status"] == "ready"

        assert "X-Request-ID" in ready_response.headers
