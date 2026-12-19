import json

from fastapi.testclient import TestClient

from forgecode.agent.graph import create_agent_graph
from forgecode.api.dependencies import get_agent_graph
from forgecode.api.main import create_app
from forgecode.core.config import Settings
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import (
    CompletionRequest,
    ModelResponse,
)

VALID_PLAN = {
    "objective": "Build a user authentication API.",
    "steps": [
        {
            "title": "Create authentication schemas",
            "description": "Define Pydantic schemas for login and registration.",
        },
        {
            "title": "Implement authentication routes",
            "description": "Create FastAPI routes for registration and login.",
        },
    ],
    "assumptions": ["FastAPI is already installed."],
    "risks": ["Passwords must be securely hashed."],
}


class FakeModelGateway(ModelGateway):
    """Mock gateway for API integration tests."""

    def __init__(self):
        self.content = json.dumps(VALID_PLAN)

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        return ModelResponse(
            content=self.content,
            model="forgecode-test",
        )

    async def close(self) -> None:
        pass


def create_test_app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    settings = Settings(
        environment="testing",
        workspace_root=tmp_path / "workspace",
    )

    app = create_app(settings)

    graph = create_agent_graph(FakeModelGateway())

    app.dependency_overrides[get_agent_graph] = lambda: graph

    return app


def test_agent_task_creation_and_approval(tmp_path, monkeypatch):
    app = create_test_app(tmp_path, monkeypatch)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agent/tasks",
            json={
                "task": "Build a user authentication API using FastAPI."
            },
        )

        assert response.status_code == 201

        result = response.json()

        assert result["status"] == "awaiting_approval"
        assert result["plan"]["objective"] == VALID_PLAN["objective"]

        thread_id = result["thread_id"]

        approval = client.post(
            f"/api/v1/agent/tasks/{thread_id}/approval",
            json={
                "approved": True,
                "feedback": "Plan approved.",
            },
        )

        assert approval.status_code == 200
        assert approval.json()["status"] == "approved"
        assert approval.json()["feedback"] == "Plan approved."

    app.dependency_overrides.clear()


def test_agent_task_rejection(tmp_path, monkeypatch):
    app = create_test_app(tmp_path, monkeypatch)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agent/tasks",
            json={
                "task": "Build a user authentication API."
            },
        )

        thread_id = response.json()["thread_id"]

        rejection = client.post(
            f"/api/v1/agent/tasks/{thread_id}/approval",
            json={
                "approved": False,
                "feedback": "Please revise the plan.",
            },
        )

        assert rejection.status_code == 200
        assert rejection.json()["status"] == "rejected"

    app.dependency_overrides.clear()


def test_agent_unknown_thread_returns_404(tmp_path, monkeypatch):
    app = create_test_app(tmp_path, monkeypatch)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agent/tasks/00000000-0000-0000-0000-000000000001/approval",
            json={
                "approved": True,
                "feedback": "Approved.",
            },
        )

        assert response.status_code == 404

    app.dependency_overrides.clear()