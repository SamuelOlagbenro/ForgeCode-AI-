import asyncio
from pathlib import Path
from typing import cast
from unittest.mock import MagicMock

from forgecode.agent.nodes import create_agent_nodes
from forgecode.agent.self_correction import (
    SelfCorrectionController,
    SelfCorrectionState,
)
from forgecode.agent.state import AgentState
from forgecode.model_gateway.base import ModelProvider
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import CompletionRequest, ModelResponse
from forgecode.testing.result_parser import (
    ParsedTestResult,
    TestFailure,
)


class FakeModelGateway(ModelGateway):
    """Mock model gateway for node integration tests."""

    def __init__(self) -> None:
        super().__init__(
            provider=cast(ModelProvider, MagicMock()),
            model_name="forgecode-test",
        )

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        return ModelResponse(
            content="{}",
            model="forgecode-test",
        )

    async def close(self) -> None:
        pass


def make_state(diagnostics: dict) -> AgentState:
    """Create an agent state containing test diagnostics."""

    return {
        "task": "Test failure-context integration.",
        "target_path": None,
        "plan": None,
        "proposal": None,
        "edit_preview": None,
        "edit_result": None,
        "test_result": {
            "status": diagnostics["status"],
            "diagnostics": diagnostics,
        },
        "status": "analyzing_tests",
        "feedback": "",
        "validation_errors": [],
        "error": None,
    }


def test_failed_tests_build_failure_context(tmp_path: Path) -> None:
    async def run_test() -> None:
        test_file = tmp_path / "tests" / "test_example.py"
        test_file.parent.mkdir(parents=True)
        test_file.write_text(
            "def test_failure():\n"
            "    assert 1 == 2\n",
            encoding="utf-8",
        )

        gateway = FakeModelGateway()
        nodes = create_agent_nodes(gateway, tmp_path)

        diagnostics = ParsedTestResult(
            status="failed",
            failed=1,
            failures=[
                TestFailure(
                    node_id="tests/test_example.py::test_failure",
                    message="assert 1 == 2",
                    exception_type="AssertionError",
                )
            ],
        )

        result = await nodes["test_analysis"](
            make_state(diagnostics.model_dump())
        )

        assert result["status"] == "failed"
        assert result["failure_analysis"]["status"] == "analyzed"
        assert result["failure_context"] is not None

        context = result["failure_context"]

        assert "tests/test_example.py" in context["relevant_source_files"]
        assert context["failed_test_ids"] == [
            "tests/test_example.py::test_failure"
        ]
        assert "assert 1 == 2" in context["relevant_source_files"][
            "tests/test_example.py"
        ]

    asyncio.run(run_test())


def test_successful_tests_do_not_build_failure_context() -> None:
    async def run_test() -> None:
        gateway = FakeModelGateway()
        nodes = create_agent_nodes(gateway)

        diagnostics = ParsedTestResult(
            status="succeeded",
            total=1,
            passed=1,
        )

        result = await nodes["test_analysis"](
            make_state(diagnostics.model_dump())
        )

        assert result["status"] == "completed"
        assert result["failure_analysis"]["status"] == "no_failures"
        assert result["failure_context"] is None

    asyncio.run(run_test())


def test_failed_tests_without_workspace_do_not_build_context() -> None:
    async def run_test() -> None:
        gateway = FakeModelGateway()
        nodes = create_agent_nodes(gateway)

        diagnostics = ParsedTestResult(
            status="failed",
            failed=1,
            failures=[
                TestFailure(
                    node_id="tests/test_example.py::test_failure",
                    message="assert 1 == 2",
                    exception_type="AssertionError",
                )
            ],
        )

        result = await nodes["test_analysis"](
            make_state(diagnostics.model_dump())
        )

        assert result["status"] == "failed"
        assert result["failure_analysis"]["status"] == "analyzed"
        assert result["failure_context"] is None

    asyncio.run(run_test())


def test_invalid_diagnostics_return_controlled_failure() -> None:
    async def run_test() -> None:
        gateway = FakeModelGateway()
        nodes = create_agent_nodes(gateway)

        state = make_state({"status": "invalid"})

        result = await nodes["test_analysis"](state)

        assert result["status"] == "failed"
        assert result["error"] == (
            "Test diagnostics could not be analyzed."
        )

    asyncio.run(run_test())

def make_testing_correction_state(
    diagnostics: ParsedTestResult,
    max_iterations: int = 2,
) -> AgentState:
    """Create a state with an approved correction currently being tested."""

    controller = SelfCorrectionController(
        SelfCorrectionState(
            task="Fix failing unit tests",
            max_iterations=max_iterations,
        )
    )

    controller.start_attempt()
    controller.record_failure_analysis(
        {
            "status": "analyzed",
            "findings": [{"category": "assertion"}],
        }
    )
    controller.submit_proposal(
        {"description": "Correct the failing implementation"}
    )
    controller.decide_approval("approved")
    controller.start_testing()

    state = make_state(diagnostics.model_dump())
    state["correction_status"] = "testing"
    state["correction_iteration"] = controller.state.iteration
    state["max_correction_iterations"] = max_iterations
    state["correction_history"] = [
        attempt.model_dump(mode="json")
        for attempt in controller.state.history
    ]
    state["correction_controller_state"] = (
        controller.state.model_dump(mode="json")
    )

    return state


def test_correction_test_success_completes_controller() -> None:
    async def run_test() -> None:
        nodes = create_agent_nodes(FakeModelGateway())

        diagnostics = ParsedTestResult(
            status="succeeded",
            total=1,
            passed=1,
        )

        result = await nodes["test_analysis"](
            make_testing_correction_state(diagnostics)
        )

        assert result["status"] == "completed"
        assert result["correction_status"] == "completed"
        assert result["correction_controller_state"]["status"] == "completed"
        assert result["correction_history"][0]["outcome"] == "passed"

    asyncio.run(run_test())


def test_correction_test_failure_allows_bounded_retry() -> None:
    async def run_test() -> None:
        nodes = create_agent_nodes(FakeModelGateway())

        diagnostics = ParsedTestResult(
            status="failed",
            total=1,
            failed=1,
        )

        result = await nodes["test_analysis"](
            make_testing_correction_state(
                diagnostics,
                max_iterations=2,
            )
        )

        assert result["status"] == "failed"
        assert result["correction_status"] == "retry_ready"
        assert result["correction_iteration"] == 1
        assert result["correction_controller_state"]["status"] == "retry_ready"
        assert result["correction_history"][0]["outcome"] == "failed"

    asyncio.run(run_test())


def test_collection_error_exhausts_final_correction_attempt() -> None:
    async def run_test() -> None:
        nodes = create_agent_nodes(FakeModelGateway())

        diagnostics = ParsedTestResult(
            status="collection_error",
            total=1,
            errors=1,
            collection_errors=[
                "tests/test_example.py: ImportError"
            ],
        )

        result = await nodes["test_analysis"](
            make_testing_correction_state(
                diagnostics,
                max_iterations=1,
            )
        )

        assert result["correction_status"] == "exhausted"
        assert result["correction_controller_state"]["status"] == "exhausted"
        assert result["correction_history"][0]["outcome"] == "failed"

    asyncio.run(run_test())


def test_unknown_test_result_stops_automatic_correction() -> None:
    async def run_test() -> None:
        nodes = create_agent_nodes(FakeModelGateway())

        diagnostics = ParsedTestResult(
            status="unknown",
            summary="Pytest diagnostics could not be interpreted.",
        )

        result = await nodes["test_analysis"](
            make_testing_correction_state(diagnostics)
        )

        assert result["status"] == "failed"
        assert result["correction_status"] == "failed"
        assert result["correction_controller_state"]["status"] == "failed"

    asyncio.run(run_test())
