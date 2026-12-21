import json
from pathlib import Path
from typing import Any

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
                "Modify the greeting function to return the requested text."
            ),
        }
    ],
    "assumptions": [],
    "risks": [],
}


GENERATED_CODE = {
    "new_content": ("def greet():\n    return 'Hello ForgeCode'\n"),
    "reason": "Updated the greeting function.",
}


class FakeModelGateway(ModelGateway):
    """Return predefined responses for API integration tests."""

    def __init__(self) -> None:
        self.responses = [
            json.dumps({"paths": ["main.py"]}),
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

    source.write_bytes(b"def greet():\n    return 'Hello'\n")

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

        assert source.read_bytes() == (b"def greet():\n    return 'Hello ForgeCode'\n")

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


class FakeExecutionResult:
    """Mock successful Docker execution result."""

    status = "succeeded"
    stderr = ""

    def model_dump(self) -> dict[str, object]:
        return {
            "status": "succeeded",
            "exit_code": 0,
            "stdout": "3 passed\n",
            "stderr": "",
            "duration_seconds": 0.5,
            "output_truncated": False,
            "command": ["python", "-m", "pytest", "-q"],
        }


class FakeDockerExecutor:
    """Mock Docker executor and record execution requests."""

    calls: list[Any] = []

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root

    async def execute(self, request: Any) -> FakeExecutionResult:
        self.calls.append(request)
        return FakeExecutionResult()


def start_execution_task(client: TestClient) -> str:
    """Create a file-editing task with an execution request."""

    response = client.post(
        "/api/v1/agent/tasks",
        json={
            "task": "Update the greeting function in main.py.",
            "target_path": "main.py",
            "execution_command": [
                "python",
                "-m",
                "pytest",
                "-q",
            ],
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "awaiting_approval"

    return response.json()["thread_id"]


def approve_execution(
    client: TestClient,
    thread_id: str,
    approved: bool,
):
    """Submit the independent Docker execution decision."""

    return client.post(
        f"/api/v1/agent/tasks/{thread_id}/execution-approval",
        json={
            "approved": approved,
            "feedback": "Execution decision submitted.",
        },
    )


def prepare_execution_approval(
    client: TestClient,
    thread_id: str,
):
    """Approve the plan and edit, then reach execution approval."""

    plan_response = approve_plan(client, thread_id)

    assert plan_response.status_code == 200
    assert plan_response.json()["status"] == "awaiting_edit_approval"

    edit_response = approve_edit(
        client,
        thread_id,
        approved=True,
    )

    assert edit_response.status_code == 200
    assert edit_response.json()["status"] == "awaiting_execution_approval"

    return edit_response


def test_api_rejects_execution_without_calling_docker(
    tmp_path,
    monkeypatch,
):
    FakeDockerExecutor.calls = []

    monkeypatch.setattr(
        "forgecode.agent.nodes.DockerExecutor",
        FakeDockerExecutor,
    )

    client, workspace, app = create_test_client(tmp_path)

    (workspace / "main.py").write_text(
        "def greet():\n    return 'Hello'\n",
        encoding="utf-8",
    )

    with client:
        thread_id = start_execution_task(client)

        # Execution approval must not be accepted before plan approval.
        early_response = approve_execution(
            client,
            thread_id,
            approved=True,
        )

        assert early_response.status_code == 409

        prepare_execution_approval(client, thread_id)

        # Docker must not have executed anything yet.
        assert FakeDockerExecutor.calls == []

        rejection = approve_execution(
            client,
            thread_id,
            approved=False,
        )

        assert rejection.status_code == 200
        assert rejection.json()["status"] == "rejected"

        # Rejection must never invoke Docker.
        assert FakeDockerExecutor.calls == []

        # The same execution approval cannot be reused.
        repeated_approval = approve_execution(
            client,
            thread_id,
            approved=True,
        )

        assert repeated_approval.status_code == 409
        assert FakeDockerExecutor.calls == []

    app.dependency_overrides.clear()


def test_api_executes_only_after_explicit_execution_approval(
    tmp_path,
    monkeypatch,
):
    FakeDockerExecutor.calls = []

    monkeypatch.setattr(
        "forgecode.agent.nodes.DockerExecutor",
        FakeDockerExecutor,
    )

    client, workspace, app = create_test_client(tmp_path)

    (workspace / "main.py").write_text(
        "def greet():\n    return 'Hello'\n",
        encoding="utf-8",
    )

    with client:
        thread_id = start_execution_task(client)

        approval_state = prepare_execution_approval(
            client,
            thread_id,
        )

        assert approval_state.json()["status"] == "awaiting_execution_approval"

        # Still no Docker call before the third approval.
        assert FakeDockerExecutor.calls == []

        execution_response = approve_execution(
            client,
            thread_id,
            approved=True,
        )

        assert execution_response.status_code == 200

        result = execution_response.json()

        assert result["status"] == "completed"
        assert result["execution_result"]["status"] == "succeeded"
        assert result["execution_result"]["exit_code"] == 0

        assert len(FakeDockerExecutor.calls) == 1

        executed_request = FakeDockerExecutor.calls[0]

        assert executed_request.command == [
            "python",
            "-m",
            "pytest",
            "-q",
        ]

        # A completed execution cannot be approved again.
        repeated_approval = approve_execution(
            client,
            thread_id,
            approved=True,
        )

        assert repeated_approval.status_code == 409
        assert len(FakeDockerExecutor.calls) == 1

    app.dependency_overrides.clear()
