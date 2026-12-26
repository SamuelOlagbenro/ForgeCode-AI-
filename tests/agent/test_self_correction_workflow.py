"""End-to-end tests for approval-gated iterative self-correction."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from forgecode.agent.graph import (
    create_correction_approval_node,
    create_test_approval_node,
    route_after_apply_edit,
    route_after_correction_approval,
    route_after_correction_generation,
    route_after_test_analysis,
    route_after_test_approval,
    route_after_test_discovery,
    route_after_test_execution,
    route_after_test_preparation,
)
from forgecode.agent.nodes import create_agent_nodes
from forgecode.agent.state import AgentState
from forgecode.model_gateway.base import ModelProvider
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import CompletionRequest, ModelResponse
from forgecode.runtime.execution_schemas import ExecutionRequest, ExecutionResult


class SequencedCorrectionGateway(ModelGateway):
    """Return deterministic correction payloads without external inference."""

    def __init__(self, responses: list[dict[str, Any]]) -> None:
        super().__init__(
            provider=cast(ModelProvider, MagicMock()),
            model_name="forgecode-stage10-test",
        )
        self.responses = responses
        self.requests: list[CompletionRequest] = []

    async def complete(self, request: CompletionRequest) -> ModelResponse:
        self.requests.append(request)
        if not self.responses:
            raise RuntimeError("No mocked correction response remains.")
        return ModelResponse(
            content=json.dumps(self.responses.pop(0)),
            model="forgecode-stage10-test",
        )

    async def close(self) -> None:
        return None


class IterativeFakeDockerExecutor:
    """Simulate two failed test runs followed by a passing verification."""

    calls: list[list[str]] = []

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        self.calls.append(request.command)
        source = (
            self.workspace_root / "myapp" / "service.py"
        ).read_text(encoding="utf-8")

        if "return 3" in source:
            return ExecutionResult(
                status="succeeded",
                exit_code=0,
                stdout="1 passed in 0.10s",
                command=request.command,
                duration_seconds=0.10,
            )

        current_return = next(
            line.strip()
            for line in source.splitlines()
            if line.strip().startswith("return ")
        )
        actual_value = current_return.removeprefix("return ")
        failed_output = "\n".join(
            [
                "=================================== FAILURES "
                "==================================",
                "______________________________ test_calculate "
                "______________________________",
                "Traceback (most recent call last):",
                '  File "/workspace/myapp/service.py", line 2, in calculate',
                f"    {current_return}",
                f"AssertionError: assert {actual_value} == 3",
                "=========================== short test summary info "
                "============================",
                "FAILED tests/test_service.py::test_calculate "
                f"- AssertionError: assert {actual_value} == 3",
                "1 failed in 0.10s",
            ]
        )
        return ExecutionResult(
            status="failed",
            exit_code=1,
            stdout=failed_output,
            command=request.command,
            duration_seconds=0.10,
        )


def _correction(new_value: int, reason: str) -> dict[str, Any]:
    new_content = f"def calculate():\n    return {new_value}\n"
    return {
        "diagnosis": (
            "The implementation returns the wrong value; "
            f"use {new_value}."
        ),
        "confidence": 0.96,
        "edits": [
            {
                "path": "myapp/service.py",
                "new_content": new_content,
                "reason": reason,
            }
        ],
        "tests_to_run": ["pytest tests/test_service.py"],
    }


def _create_workflow(gateway: ModelGateway, workspace: Path):
    """Build the production test and correction nodes as a compact graph."""

    nodes = create_agent_nodes(gateway, workspace)
    builder = StateGraph(AgentState)

    builder.add_node("test_analysis", nodes["test_analysis"])
    builder.add_node("correction_generation", nodes["correction_generation"])
    builder.add_node("correction_approval", create_correction_approval_node())
    builder.add_node("apply_correction", nodes["apply_correction"])
    builder.add_node("test_discovery", nodes["test_discovery"])
    builder.add_node("test_preparation", nodes["test_preparation"])
    builder.add_node("test_approval", create_test_approval_node())
    builder.add_node("test_execution", nodes["test_execution"])

    builder.add_edge(START, "test_discovery")
    builder.add_conditional_edges(
        "test_discovery",
        route_after_test_discovery,
        {"test_preparation": "test_preparation", END: END},
    )
    builder.add_conditional_edges(
        "test_preparation",
        route_after_test_preparation,
        {"test_approval": "test_approval", END: END},
    )
    builder.add_conditional_edges(
        "test_approval",
        route_after_test_approval,
        {"test_execution": "test_execution", END: END},
    )
    builder.add_conditional_edges(
        "test_execution",
        route_after_test_execution,
        {"test_analysis": "test_analysis", END: END},
    )
    builder.add_conditional_edges(
        "test_analysis",
        route_after_test_analysis,
        {"correction_generation": "correction_generation", END: END},
    )
    builder.add_conditional_edges(
        "correction_generation",
        route_after_correction_generation,
        {"correction_approval": "correction_approval", END: END},
    )
    builder.add_conditional_edges(
        "correction_approval",
        route_after_correction_approval,
        {"apply_correction": "apply_correction", END: END},
    )
    builder.add_conditional_edges(
        "apply_correction",
        route_after_apply_edit,
        {"test_discovery": "test_discovery", END: END},
    )

    return builder.compile(checkpointer=InMemorySaver())


@pytest.mark.asyncio
async def test_iterative_correction_requires_two_approvals_per_iteration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run initial tests, one failed correction, and a successful retry."""

    IterativeFakeDockerExecutor.calls = []
    monkeypatch.setattr(
        "forgecode.agent.nodes.DockerExecutor",
        IterativeFakeDockerExecutor,
    )

    package = tmp_path / "myapp"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    source = package / "service.py"
    source.write_text(
        "def calculate():\n    return 1\n",
        encoding="utf-8",
    )

    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_service.py").write_text(
        "from myapp.service import calculate\n\n"
        "def test_calculate():\n"
        "    assert calculate() == 3\n",
        encoding="utf-8",
    )

    gateway = SequencedCorrectionGateway(
        [
            _correction(2, "First focused correction."),
            _correction(3, "Correct the remaining return value."),
        ]
    )
    graph = _create_workflow(gateway, tmp_path)
    config: RunnableConfig = {
        "configurable": {"thread_id": "stage-10-iterative-e2e"}
    }

    initial_state: AgentState = {
        "task": "Correct the calculate implementation until tests pass.",
        "target_path": None,
        "plan": None,
        "proposal": None,
        "edit_preview": None,
        "edit_result": None,
        "run_tests": True,
        "max_correction_iterations": 2,
        "status": "discovering_tests",
        "feedback": "",
        "validation_errors": [],
        "error": None,
    }

    # The initial test run is discovered and separately approved.
    initial_test_pause = await graph.ainvoke(initial_state, config=config)
    assert initial_test_pause["status"] == "awaiting_test_approval"
    assert IterativeFakeDockerExecutor.calls == []
    assert source.read_text(encoding="utf-8").endswith("return 1\n")

    # The first failing run feeds diagnosis and correction generation.
    first_correction_pause = await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Initial tests approved.",
            }
        ),
        config=config,
    )
    assert first_correction_pause["correction_status"] == "awaiting_approval"
    assert source.read_text(encoding="utf-8").endswith("return 1\n")
    assert len(IterativeFakeDockerExecutor.calls) == 1
    assert graph.get_state(config).next == ("correction_approval",)

    # Correction approval applies the edit, then test approval pauses again.
    first_test_pause = await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Correction 1 approved.",
            }
        ),
        config=config,
    )
    assert first_test_pause["status"] == "awaiting_test_approval"
    assert source.read_text(encoding="utf-8").endswith("return 2\n")
    assert len(IterativeFakeDockerExecutor.calls) == 1

    # The first corrected verification fails and starts the second attempt.
    second_correction_pause = await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Verification run approved.",
            }
        ),
        config=config,
    )
    assert second_correction_pause["correction_status"] == "awaiting_approval"
    assert second_correction_pause["correction_iteration"] == 2
    assert second_correction_pause["correction_history"][0]["outcome"] == "failed"
    assert source.read_text(encoding="utf-8").endswith("return 2\n")
    assert len(IterativeFakeDockerExecutor.calls) == 2

    # Attempt 2 still requires correction approval and test-run approval.
    second_test_pause = await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Correction 2 approved.",
            }
        ),
        config=config,
    )
    assert second_test_pause["status"] == "awaiting_test_approval"
    assert source.read_text(encoding="utf-8").endswith("return 3\n")
    assert len(IterativeFakeDockerExecutor.calls) == 2

    final_state = await graph.ainvoke(
        Command(
            resume={
                "approved": True,
                "feedback": "Final verification approved.",
            }
        ),
        config=config,
    )

    assert final_state["status"] == "completed"
    assert final_state["correction_status"] == "completed"
    assert final_state["correction_iteration"] == 2
    assert [item["outcome"] for item in final_state["correction_history"]] == [
        "failed",
        "passed",
    ]
    assert len(IterativeFakeDockerExecutor.calls) == 3
    assert source.read_text(encoding="utf-8").endswith("return 3\n")
    assert not gateway.responses
