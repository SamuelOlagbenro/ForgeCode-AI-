import asyncio
import json
from pathlib import Path
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from forgecode.agent.graph import create_agent_graph
from forgecode.agent.state import AgentState
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import (
    CompletionRequest,
    ModelResponse,
)
from forgecode.runtime.execution_schemas import ExecutionResult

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
    "new_content": "def greet():\n    return 'Hello ForgeCode'\n",
    "reason": "Updated the greeting function.",
}


class SequencedFakeModelGateway(ModelGateway):
    """Return predefined responses for planning and code generation."""

    def __init__(self, responses: list[str]) -> None:
        self.responses = responses

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        if not self.responses:
            raise RuntimeError("No mock model responses remain.")

        return ModelResponse(
            content=self.responses.pop(0),
            model="forgecode-test",
        )

    async def close(self) -> None:
        pass


def create_initial_state() -> AgentState:
    """Create the initial state for a file-editing task."""

    return {
        "task": "Update the greeting function in main.py.",
        "target_path": "main.py",
        "plan": None,
        "proposal": None,
        "edit_preview": None,
        "edit_result": None,
        "status": "pending",
        "feedback": "",
        "validation_errors": [],
        "error": None,
    }


def create_gateway() -> SequencedFakeModelGateway:
    """Create the standard three-response model gateway."""

    return SequencedFakeModelGateway(
        responses=[
            json.dumps({"paths": ["main.py"]}),
            json.dumps(VALID_PLAN),
            json.dumps(GENERATED_CODE),
        ]
    )


def create_testing_gateway() -> SequencedFakeModelGateway:
    """Create a gateway for workspaces with additional test files."""

    return SequencedFakeModelGateway(
        responses=[
            json.dumps({"paths": ["main.py"]}),
            json.dumps(VALID_PLAN),
            json.dumps({"paths": []}),
            json.dumps(GENERATED_CODE),
        ]
    )


def test_file_edit_requires_second_approval(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        original_content = b"def greet():\n    return 'Hello'\n"
        source.write_bytes(original_content)

        graph = create_agent_graph(
            create_gateway(),
            workspace_root=tmp_path,
        )

        config: RunnableConfig = {
            "configurable": {"thread_id": "file-edit-approval-001"}
        }

        # Stage 1: Generate and review the implementation plan.
        plan_state = await graph.ainvoke(
            create_initial_state(),
            config=config,
        )

        assert plan_state["status"] == "awaiting_approval"

        assert source.read_bytes() == original_content

        # Stage 2: Approve the implementation plan.
        edit_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": True,
                    "feedback": "Implementation plan approved.",
                }
            ),
            config=config,
        )

        # Code must now be waiting for its own approval.
        assert edit_state["status"] == "awaiting_edit_approval"

        assert edit_state["edit_preview"] is not None

        assert source.read_bytes() == original_content

        snapshot = graph.get_state(config)

        assert snapshot.next == ("edit_approval",)

    asyncio.run(run_test())


def test_approved_code_edit_modifies_file(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        source.write_bytes(b"def greet():\n    return 'Hello'\n")

        graph = create_agent_graph(
            create_gateway(),
            workspace_root=tmp_path,
        )

        config: RunnableConfig = {
            "configurable": {"thread_id": "file-edit-approved-001"}
        }

        await graph.ainvoke(
            create_initial_state(),
            config=config,
        )

        await graph.ainvoke(
            Command(
                resume={
                    "approved": True,
                    "feedback": "Plan approved.",
                }
            ),
            config=config,
        )

        # Approve the generated code separately.
        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": True,
                    "feedback": "Code changes approved.",
                }
            ),
            config=config,
        )

        assert final_state["status"] == "completed"

        assert source.read_bytes() == (b"def greet():\n    return 'Hello ForgeCode'\n")

        assert final_state["edit_result"]["path"] == "main.py"

    asyncio.run(run_test())


def test_rejected_code_edit_does_not_modify_file(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        original_content = b"def greet():\n    return 'Hello'\n"
        source.write_bytes(original_content)

        graph = create_agent_graph(
            create_gateway(),
            workspace_root=tmp_path,
        )

        config: RunnableConfig = {
            "configurable": {"thread_id": "file-edit-rejected-001"}
        }

        await graph.ainvoke(
            create_initial_state(),
            config=config,
        )

        await graph.ainvoke(
            Command(
                resume={
                    "approved": True,
                    "feedback": "Plan approved.",
                }
            ),
            config=config,
        )

        # Reject the generated code.
        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": False,
                    "feedback": "The proposed changes need revision.",
                }
            ),
            config=config,
        )

        assert final_state["status"] == "rejected"

        assert source.read_bytes() == original_content

        assert final_state["edit_result"] is None

    asyncio.run(run_test())


class FakeExecutionResult:
    """Successful Docker execution result for workflow tests."""

    status = "succeeded"
    stderr = ""
    stdout = "3 passed in 0.5s"

    def model_dump(self) -> dict[str, Any]:
        return {
            "status": "succeeded",
            "exit_code": 0,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration_seconds": 0.5,
            "output_truncated": False,
            "command": ["python", "-m", "pytest", "-q"],
        }


class FakeDockerExecutor:
    """Record Docker calls without starting real containers."""

    calls: list[Any] = []

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root

    async def execute(self, request: Any) -> ExecutionResult:
        self.calls.append(request)

        return ExecutionResult(
            status="succeeded",
            exit_code=0,
            stdout="3 passed in 0.5s",
            stderr="",
            duration_seconds=0.5,
            output_truncated=False,
            command=request.command,
        )


async def advance_to_execution_approval(graph, config, state):
    """Complete plan and edit approvals and pause for execution approval."""

    await graph.ainvoke(state, config=config)

    await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Plan approved.",
            }
        ),
        config=config,
    )

    result = await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Code changes approved.",
            }
        ),
        config=config,
    )

    return result


def test_execution_requires_separate_approval(tmp_path, monkeypatch):
    async def run_test():
        source = tmp_path / "main.py"
        source.write_text(
            "def greet():\n    return 'Hello'\n",
            encoding="utf-8",
        )

        FakeDockerExecutor.calls = []

        monkeypatch.setattr(
            "forgecode.agent.nodes.DockerExecutor",
            FakeDockerExecutor,
        )

        state = create_initial_state()
        state["execution_command"] = [
            "python",
            "-m",
            "pytest",
            "-q",
        ]

        graph = create_agent_graph(
            create_gateway(),
            workspace_root=tmp_path,
        )

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "execution-rejection-001",
            }
        }

        paused_state = await advance_to_execution_approval(
            graph,
            config,
            state,
        )

        assert paused_state["status"] == "awaiting_execution_approval"

        snapshot = graph.get_state(config)
        assert snapshot.next == ("execution_approval",)

        # Docker must not run before execution approval.
        assert FakeDockerExecutor.calls == []

        # Explicitly reject execution.
        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": False,
                    "feedback": "Execution rejected.",
                }
            ),
            config=config,
        )

        assert final_state["status"] == "rejected"
        assert FakeDockerExecutor.calls == []

    asyncio.run(run_test())


def test_approved_execution_calls_docker(tmp_path, monkeypatch):
    async def run_test():
        source = tmp_path / "main.py"
        source.write_text(
            "def greet():\n    return 'Hello'\n",
            encoding="utf-8",
        )

        FakeDockerExecutor.calls = []

        monkeypatch.setattr(
            "forgecode.agent.nodes.DockerExecutor",
            FakeDockerExecutor,
        )

        state = create_initial_state()
        state["execution_command"] = [
            "python",
            "-m",
            "pytest",
            "-q",
        ]

        graph = create_agent_graph(
            create_gateway(),
            workspace_root=tmp_path,
        )

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "execution-approval-001",
            }
        }

        paused_state = await advance_to_execution_approval(
            graph,
            config,
            state,
        )

        assert paused_state["status"] == "awaiting_execution_approval"
        assert FakeDockerExecutor.calls == []

        # Explicitly approve execution.
        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": True,
                    "feedback": "Execution approved.",
                }
            ),
            config=config,
        )

        assert final_state["status"] == "completed"
        assert len(FakeDockerExecutor.calls) == 1

        assert final_state["execution_result"]["status"] == "succeeded"

    asyncio.run(run_test())


async def advance_to_test_approval(graph, config, state):
    """Complete plan and edit approvals and pause for test approval."""

    await graph.ainvoke(state, config=config)

    await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Plan approved.",
            }
        ),
        config=config,
    )

    return await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Code changes approved.",
            }
        ),
        config=config,
    )


def test_testing_workflow_requires_separate_approval(tmp_path, monkeypatch):
    async def run_test():
        source = tmp_path / "main.py"
        source.write_text(
            "def greet():\n    return 'Hello'\n",
            encoding="utf-8",
        )

        test_file = tmp_path / "tests" / "test_sample.py"
        test_file.parent.mkdir(parents=True)
        test_file.write_text(
            "def test_sample():\n    assert True\n",
            encoding="utf-8",
        )

        FakeDockerExecutor.calls = []

        monkeypatch.setattr(
            "forgecode.agent.nodes.DockerExecutor",
            FakeDockerExecutor,
        )

        state = create_initial_state()
        state["run_tests"] = True

        graph = create_agent_graph(
            create_testing_gateway(),
            workspace_root=tmp_path,
        )

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "test-approval-rejection-001",
            }
        }

        paused_state = await advance_to_test_approval(
            graph,
            config,
            state,
        )

        assert paused_state["status"] == "awaiting_test_approval"
        assert paused_state["test_discovery"]["test_files"] == [
            "tests/test_sample.py",
        ]

        snapshot = graph.get_state(config)
        assert snapshot.next == ("test_approval",)

        # Test preparation must not execute Docker.
        assert FakeDockerExecutor.calls == []

        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": False,
                    "feedback": "Test execution rejected.",
                }
            ),
            config=config,
        )

        assert final_state["status"] == "rejected"
        assert FakeDockerExecutor.calls == []

    asyncio.run(run_test())


def test_approved_testing_workflow_executes_and_analyzes(tmp_path, monkeypatch):
    async def run_test():
        source = tmp_path / "main.py"
        source.write_text(
            "def greet():\n    return 'Hello'\n",
            encoding="utf-8",
        )

        test_file = tmp_path / "tests" / "test_sample.py"
        test_file.parent.mkdir(parents=True)
        test_file.write_text(
            "def test_sample():\n    assert True\n",
            encoding="utf-8",
        )

        FakeDockerExecutor.calls = []

        monkeypatch.setattr(
            "forgecode.agent.nodes.DockerExecutor",
            FakeDockerExecutor,
        )

        state = create_initial_state()
        state["run_tests"] = True

        graph = create_agent_graph(
            create_testing_gateway(),
            workspace_root=tmp_path,
        )

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "test-approval-success-001",
            }
        }

        paused_state = await advance_to_test_approval(
            graph,
            config,
            state,
        )

        assert paused_state["status"] == "awaiting_test_approval"
        assert FakeDockerExecutor.calls == []

        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": True,
                    "feedback": "Test execution approved.",
                }
            ),
            config=config,
        )

        assert final_state["status"] == "completed"
        assert len(FakeDockerExecutor.calls) == 1

        assert final_state["test_result"]["status"] == "succeeded"
        assert final_state["test_result"]["diagnostics"]["passed"] == 3

        assert final_state["failure_analysis"]["status"] == "no_failures"

    asyncio.run(run_test())
