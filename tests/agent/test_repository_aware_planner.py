import asyncio
import json
from pathlib import Path

from forgecode.agent.nodes import create_agent_nodes
from forgecode.agent.state import AgentState
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import (
    CompletionRequest,
    ModelResponse,
)

VALID_PLAN = {
    "objective": "Improve the repository application.",
    "steps": [
        {
            "title": "Inspect application structure",
            "description": "Review existing application modules.",
        }
    ],
    "assumptions": [],
    "risks": [],
}


class RecordingGateway(ModelGateway):
    """Capture model requests for repository-context tests."""

    def __init__(self) -> None:
        self.requests: list[CompletionRequest] = []

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        self.requests.append(request)

        response = {"paths": ["main.py"]} if len(self.requests) == 1 else VALID_PLAN

        return ModelResponse(
            content=json.dumps(response),
            model="forgecode-test",
        )

    async def close(self) -> None:
        pass


def test_planner_receives_repository_context(tmp_path: Path) -> None:
    async def run_test() -> None:
        (tmp_path / "main.py").write_text(
            "print('hello')",
            encoding="utf-8",
        )

        (tmp_path / "pyproject.toml").write_text(
            "[project]",
            encoding="utf-8",
        )

        gateway = RecordingGateway()

        nodes = create_agent_nodes(
            gateway,
            workspace_root=tmp_path,
        )

        state: AgentState = {
            "task": "Improve the existing application.",
            "target_path": None,
            "plan": None,
            "proposal": None,
            "edit_preview": None,
            "edit_result": None,
            "status": "pending",
            "feedback": "",
            "validation_errors": [],
            "error": None,
        }

        result = await nodes["planning"](state)

        assert result["status"] == "validating"
        assert len(gateway.requests) == 2

        selection_message = gateway.requests[0].messages[1].content
        assert "main.py" in selection_message

        user_message = gateway.requests[1].messages[1].content
        payload = json.loads(user_message.split("\n\n", 1)[1])

        context = payload["repository_context"]

        assert payload["task"] == state["task"]
        assert "main.py" in context["file_paths"]
        assert "pyproject.toml" in context["file_paths"]
        assert context["summary"]["languages"] == {"Python": 1}

        selected_files = payload["selected_source_files"]["files"]

        assert "main.py" in selected_files
        assert selected_files["main.py"] == "print('hello')"

    asyncio.run(run_test())
