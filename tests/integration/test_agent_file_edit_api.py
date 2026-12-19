import json
from pathlib import Path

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
    "objective": "Update the application greeting function.",
    "steps": [
        {
            "title": "Update greeting function",
            "description": (
                "Modify the greeting function to return "
                "the requested text."
            ),
        }
    ],
    "assumptions": [],
    "risks": [],
}


GENERATED_CODE = {
    "new_content": (
        "def greet():\n"
        "    return 'Hello ForgeCode'\n"
    ),
    "reason": "Updated the greeting function.",
}


class FakeModelGateway(ModelGateway):
    """Return predefined responses for API integration tests."""

    def __init__(self) -> None:
        self.responses = [
            json.dumps(VALID_PLAN),
            json.dumps(GENERATED_CODE),
        ]

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        if not self.responses:
            raise RuntimeError("No mock responses remain.")

        return ModelResponse(
            content=self.responses.pop(0),
            model="forgecode-test",
        )

    async def close(self) -> None:
        pass


def create_test_client(
    tmp_path: Path,
):
    """Create an API client with an isolated workspace."""

    workspace = tmp_path / "workspace"
    workspace.mkdir()

    settings = Settings(
        environment="testing",
        workspace_root=workspace,
    )

    app = create_app(settings)

    graph = create_agent_graph(
        FakeModelGateway(),
        workspace_root=workspace,
    )

    app.dependency_overrides[get_agent_graph] = lambda: graph

    return TestClient(app), workspace, app


def start_file_edit_task(
    client: TestClient,
) -> str:
    """Create a file-editing task and return its thread ID."""

    response = client.post(
        "/api/v1/agent/tasks",
        json={
            "task": "Update the greeting function in main.py.",
            "target_path": "main.py",
        },
    )

    assert response.status_code == 201

    result = response.json()

    assert result["status"] == "awaiting_approval"

    return result["thread_id"]


def approve_plan(
    client: TestClient,
    thread_id: str,
):
    """Approve the implementation plan."""

    return client.post(
        f"/api/v1/agent/tasks/{thread_id}/approval",
        json={
            "approved": True,
            "feedback": "Implementation plan approved.",
        },
    )


def approve_edit(
    client: TestClient,
    thread_id: str,
    approved: bool,
):
    """Approve or reject the generated code changes."""

    return client.post(
        f"/api/v1/agent/tasks/{thread_id}/edit-approval",
        json={
            "approved": approved,
            "feedback": "Review decision submitted.",
        },
    )


def test_api_requires_separate_code_edit_approval(tmp_path):
    client, workspace, app = create_test_client(tmp_path)

    source = workspace / "main.py"
    original_content = b"def greet():\n    return 'Hello'\n"
    source.write_bytes(original_content)

    with client:
        thread_id = start_file_edit_task(client)

        # Code approval cannot be submitted before plan approval.
        early_approval = approve_edit(
            client,
            thread_id,
            approved=True,
        )

        assert early_approval.status_code == 409

        # Approve the plan.
        plan_response = approve_plan(
            client,
            thread_id,
        )

        assert plan_response.status_code == 200

        result = plan_response.json()

        assert result["status"] == "awaiting_edit_approval"
        assert result["edit_preview"] is not None

        # Plan approval alone must not modify the file.
        assert source.read_bytes() == original_content

    app.dependency_overrides.clear()


def test_api_applies_code_after_second_approval(tmp_path):
    client, workspace, app = create_test_client(tmp_path)

    source = workspace / "main.py"

    source.write_bytes(
        b"def greet():\n    return 'Hello'\n"
    )

    with client:
        thread_id = start_file_edit_task(client)

        plan_response = approve_plan(
            client,
            thread_id,
        )

        assert plan_response.status_code == 200
        assert plan_response.json()["status"] == "awaiting_edit_approval"

        edit_response = approve_edit(
            client,
            thread_id,
            approved=True,
        )

        assert edit_response.status_code == 200

        result = edit_response.json()

        assert result["status"] == "completed"
        assert result["edit_result"]["path"] == "main.py"

        assert source.read_bytes() == (
            b"def greet():\n"
            b"    return 'Hello ForgeCode'\n"
        )

    app.dependency_overrides.clear()


def test_api_rejects_code_without_modifying_file(tmp_path):
    client, workspace, app = create_test_client(tmp_path)

    source = workspace / "main.py"

    original_content = b"def greet():\n    return 'Hello'\n"
    source.write_bytes(original_content)

    with client:
        thread_id = start_file_edit_task(client)

        plan_response = approve_plan(
            client,
            thread_id,
        )

        assert plan_response.status_code == 200

        edit_response = approve_edit(
            client,
            thread_id,
            approved=False,
        )

        assert edit_response.status_code == 200

        result = edit_response.json()

        assert result["status"] == "rejected"
        assert result["edit_result"] is None

        assert source.read_bytes() == original_content

    app.dependency_overrides.clear()