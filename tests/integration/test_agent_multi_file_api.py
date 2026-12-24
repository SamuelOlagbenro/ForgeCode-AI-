import json
from pathlib import Path

from fastapi.testclient import TestClient

from forgecode.agent.graph import create_agent_graph
from forgecode.api.dependencies import get_agent_graph
from forgecode.api.main import create_app
from forgecode.core.config import Settings
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import CompletionRequest, ModelResponse

VALID_PLAN = {
    "objective": "Update the greeting implementation across two files.",
    "steps": [
        {
            "title": "Update greeting",
            "description": (
                "Coordinate changes between the implementation "
                "and helper module."
            ),
        }
    ],
    "assumptions": [],
    "risks": [],
}


MULTI_FILE_SELECTION = {
    "paths": ["main.py", "utils.py"],
}


GENERATED_MULTI_FILE_CODE = {
    "edits": [
        {
            "path": "main.py",
            "new_content": (
                "from utils import greeting_message\n\n"
                "def greet():\n"
                "    return greeting_message()\n"
            ),
            "reason": "Delegate greeting generation to the helper module.",
        },
        {
            "path": "utils.py",
            "new_content": (
                "def greeting_message():\n"
                "    return 'Hello ForgeCode'\n"
            ),
            "reason": "Add the shared greeting implementation.",
        },
    ]
}


class FakeMultiFileModelGateway(ModelGateway):
    """Return predefined responses for multi-file API integration tests."""

    def __init__(self) -> None:
        self.responses = [
            json.dumps({"paths": ["main.py", "utils.py"]}),
            json.dumps(VALID_PLAN),
            json.dumps(MULTI_FILE_SELECTION),
            json.dumps(GENERATED_MULTI_FILE_CODE),
        ]

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        if not self.responses:
            raise RuntimeError("No mock responses remain.")

        return ModelResponse(
            content=self.responses.pop(0),
            model="forgecode-multi-file-test",
        )

    async def close(self) -> None:
        pass


def create_multi_file_test_client(
    tmp_path: Path,
):
    """Create an API client with a two-file isolated workspace."""

    workspace = tmp_path / "workspace"
    workspace.mkdir()

    (workspace / "main.py").write_text(
        "def greet():\n    return 'Hello'\n",
        encoding="utf-8",
    )

    (workspace / "utils.py").write_text(
        "def greeting_message():\n    return 'Hello'\n",
        encoding="utf-8",
    )

    settings = Settings(
        environment="testing",
        workspace_root=workspace,
    )

    app = create_app(settings)

    graph = create_agent_graph(
        FakeMultiFileModelGateway(),
        workspace_root=workspace,
    )

    app.dependency_overrides[get_agent_graph] = lambda: graph

    return TestClient(app), workspace, app


def start_multi_file_task(client: TestClient) -> str:
    """Create a multi-file task without specifying a target path."""

    response = client.post(
        "/api/v1/agent/tasks",
        json={
            "task": (
                "Refactor the greeting implementation across main.py "
                "and utils.py."
            ),
            "edit_mode": "multi",
        },
    )

    assert response.status_code == 201, response.text

    result = response.json()

    assert result["status"] == "awaiting_approval"

    return result["thread_id"]


def approve_plan(client: TestClient, thread_id: str):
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
    """Approve or reject the multi-file proposal."""

    return client.post(
        f"/api/v1/agent/tasks/{thread_id}/edit-approval",
        json={
            "approved": approved,
            "feedback": "Multi-file review decision submitted.",
        },
    )


def test_multi_file_api_requires_edit_approval(tmp_path: Path):
    """Verify that generated multi-file changes remain unapplied before approval."""

    client, workspace, app = create_multi_file_test_client(tmp_path)

    main_file = workspace / "main.py"
    utils_file = workspace / "utils.py"

    original_main = main_file.read_bytes()
    original_utils = utils_file.read_bytes()

    try:
        with client:
            thread_id = start_multi_file_task(client)

            plan_response = approve_plan(client, thread_id)

            assert plan_response.status_code == 200, plan_response.text

            result = plan_response.json()

            assert result["status"] == "awaiting_edit_approval"
            assert result["edit_preview"] is not None

            preview = result["edit_preview"]

            assert preview["total_files"] == 2
            assert preview["changed_files"] == 2
            assert len(preview["files"]) == 2

            assert main_file.read_bytes() == original_main
            assert utils_file.read_bytes() == original_utils

    finally:
        app.dependency_overrides.clear()


def test_multi_file_api_applies_changes_after_approval(tmp_path: Path):
    """Verify that explicit approval applies both proposed file changes."""

    client, workspace, app = create_multi_file_test_client(tmp_path)

    main_file = workspace / "main.py"
    utils_file = workspace / "utils.py"

    try:
        with client:
            thread_id = start_multi_file_task(client)

            plan_response = approve_plan(client, thread_id)

            assert plan_response.status_code == 200, plan_response.text
            assert plan_response.json()["status"] == "awaiting_edit_approval"

            # Neither file may change before edit approval.
            assert "greeting_message" not in main_file.read_text(encoding="utf-8")
            assert "Hello ForgeCode" not in utils_file.read_text(encoding="utf-8")

            edit_response = approve_edit(
                client,
                thread_id,
                approved=True,
            )

            assert edit_response.status_code == 200, edit_response.text

            result = edit_response.json()

            assert result["status"] == "completed"
            assert result["edit_result"]["total_files"] == 2
            assert result["edit_result"]["changed_files"] == 2

            assert "greeting_message" in main_file.read_text(encoding="utf-8")
            assert "Hello ForgeCode" in utils_file.read_text(encoding="utf-8")

    finally:
        app.dependency_overrides.clear()


def test_multi_file_api_rejection_preserves_all_files(tmp_path: Path):
    """Verify that rejecting a multi-file proposal leaves every file untouched."""

    client, workspace, app = create_multi_file_test_client(tmp_path)

    main_file = workspace / "main.py"
    utils_file = workspace / "utils.py"

    original_main = main_file.read_bytes()
    original_utils = utils_file.read_bytes()

    try:
        with client:
            thread_id = start_multi_file_task(client)

            plan_response = approve_plan(client, thread_id)

            assert plan_response.status_code == 200, plan_response.text
            assert plan_response.json()["status"] == "awaiting_edit_approval"

            edit_response = approve_edit(
                client,
                thread_id,
                approved=False,
            )

            assert edit_response.status_code == 200, edit_response.text

            result = edit_response.json()

            assert result["status"] == "rejected"
            assert result["edit_result"] is None

            assert main_file.read_bytes() == original_main
            assert utils_file.read_bytes() == original_utils

    finally:
        app.dependency_overrides.clear()
