import asyncio
import json

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from forgecode.agent.graph import (
    create_agent_graph,
    create_correction_approval_node,
    route_after_correction_approval,
    route_after_test_analysis,
)
from forgecode.agent.self_correction import (
    SelfCorrectionController,
    SelfCorrectionState,
)
from forgecode.agent.state import AgentState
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
            "description": "Create FastAPI routes for user registration and login.",
        },
    ],
    "assumptions": [
        "The application already uses FastAPI."
    ],
    "risks": [
        "Passwords must be securely hashed."
    ],
}


class FakeModelGateway(ModelGateway):
    """Mock gateway for testing without real model inference."""

    def __init__(self, content: str) -> None:
        self.content = content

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


def initial_state() -> AgentState:
    """Create an initial ForgeAgent state."""

    return {
        "task": "Build a user authentication API using FastAPI.",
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


def test_agent_pauses_and_resumes_after_approval() -> None:
    async def run_test() -> None:
        gateway = FakeModelGateway(json.dumps(VALID_PLAN))
        graph = create_agent_graph(gateway)

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "approval-test-001"
            }
        }

        paused_state = await graph.ainvoke(
            initial_state(),
            config=config,
        )

        assert paused_state["status"] == "awaiting_approval"

        snapshot = graph.get_state(config)

        assert snapshot.next == ("approval",)

        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": True,
                    "feedback": "Plan approved.",
                }
            ),
            config=config,
        )

        assert final_state["status"] == "approved"
        assert final_state["feedback"] == "Plan approved."

    asyncio.run(run_test())


def test_agent_handles_plan_rejection() -> None:
    async def run_test() -> None:
        gateway = FakeModelGateway(json.dumps(VALID_PLAN))
        graph = create_agent_graph(gateway)

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "rejection-test-001"
            }
        }

        await graph.ainvoke(
            initial_state(),
            config=config,
        )

        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": False,
                    "feedback": "The implementation plan needs revision.",
                }
            ),
            config=config,
        )

        assert final_state["status"] == "rejected"
        assert "revision" in final_state["feedback"]

    asyncio.run(run_test())


def test_agent_handles_invalid_model_response() -> None:
    async def run_test() -> None:
        gateway = FakeModelGateway(
            "This is not valid JSON."
        )

        graph = create_agent_graph(gateway)

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "invalid-plan-test-001"
            }
        }

        final_state = await graph.ainvoke(
            initial_state(),
            config=config,
        )

        assert final_state["status"] == "failed"
        assert final_state["error"] is not None

    asyncio.run(run_test())

def make_failed_analysis_state() -> AgentState:
    """Create a failed test-analysis state for routing tests."""

    state = initial_state()
    state["status"] = "failed"
    state["failure_context"] = {"summary": "A test failed."}
    state["failure_analysis"] = {"status": "analyzed"}

    return state


def test_first_failure_allows_initial_correction() -> None:
    state = make_failed_analysis_state()

    assert route_after_test_analysis(state) == "correction_generation"


def test_retry_ready_controller_allows_next_attempt() -> None:
    state = make_failed_analysis_state()
    state["correction_status"] = "retry_ready"
    state["correction_history"] = [{"iteration": 1}]
    state["correction_controller_state"] = {
        "status": "retry_ready",
        "iteration": 1,
        "max_iterations": 2,
    }

    assert route_after_test_analysis(state) == "correction_generation"


def test_exhausted_controller_stops_correction_routing() -> None:
    state = make_failed_analysis_state()
    state["correction_status"] = "exhausted"
    state["correction_controller_state"] = {
        "status": "exhausted",
        "iteration": 2,
        "max_iterations": 2,
    }

    assert route_after_test_analysis(state) == END


def test_inconsistent_controller_state_stops_retry() -> None:
    state = make_failed_analysis_state()
    state["correction_status"] = "testing"
    state["correction_controller_state"] = {
        "status": "retry_ready",
        "iteration": 1,
        "max_iterations": 3,
    }

    assert route_after_test_analysis(state) == END


def test_missing_failure_context_stops_correction_routing() -> None:
    state = make_failed_analysis_state()
    state["failure_context"] = None

    assert route_after_test_analysis(state) == END


def test_correction_application_requires_approval_status() -> None:
    state = initial_state()

    state["correction_status"] = "approved"
    assert route_after_correction_approval(state) == "apply_correction"

    state["correction_status"] = "rejected"
    assert route_after_correction_approval(state) == END

def make_correction_approval_state() -> AgentState:
    """Create a correction proposal awaiting human approval."""

    controller = SelfCorrectionController(
        SelfCorrectionState(
            task="Fix a failing authentication test.",
            max_iterations=3,
        )
    )

    controller.start_attempt()
    controller.record_failure_analysis({
        "status": "analyzed",
        "findings": [{"category": "assertion"}],
    })

    proposal = {
        "diagnosis": "Authentication validation is incorrect.",
        "confidence": 0.95,
        "proposal": {"description": "Correct authentication validation."},
        "tests_to_run": ["tests/test_auth.py"],
        "preview": {
            "files": [{"path": "forgecode/auth.py"}],
            "total_files": 1,
        },
    }

    controller.submit_proposal(proposal)

    state = initial_state()
    state["correction_status"] = "awaiting_approval"
    state["correction_proposal"] = proposal
    state["correction_iteration"] = 1
    state["max_correction_iterations"] = 3
    state["correction_history"] = [
        attempt.model_dump(mode="json")
        for attempt in controller.state.history
    ]
    state["correction_controller_state"] = (
        controller.state.model_dump(mode="json")
    )

    return state


def create_correction_approval_test_graph():
    """Build a minimal graph for correction approval testing."""

    builder = StateGraph(AgentState)
    builder.add_node(
        "correction_approval",
        create_correction_approval_node(),
    )
    builder.add_edge(START, "correction_approval")
    builder.add_edge("correction_approval", END)

    return builder.compile(checkpointer=InMemorySaver())


def test_correction_approval_interrupt_and_resume() -> None:
    async def run_test() -> None:
        graph = create_correction_approval_test_graph()

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "correction-approval-test-001"
            }
        }

        paused_state = await graph.ainvoke(
            make_correction_approval_state(),
            config=config,
        )

        assert paused_state["correction_status"] == "awaiting_approval"
        assert graph.get_state(config).next == ("correction_approval",)

        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": True,
                    "feedback": "Correction approved.",
                }
            ),
            config=config,
        )

        assert final_state["correction_status"] == "approved"
        assert final_state["correction_controller_state"]["status"] == "approved"
        assert final_state["correction_history"][0]["approval"] == "approved"

    asyncio.run(run_test())


def test_correction_rejection_interrupt_and_resume() -> None:
    async def run_test() -> None:
        graph = create_correction_approval_test_graph()

        config: RunnableConfig = {
            "configurable": {
                "thread_id": "correction-rejection-test-001"
            }
        }

        await graph.ainvoke(
            make_correction_approval_state(),
            config=config,
        )

        final_state = await graph.ainvoke(
            Command(
                resume={
                    "approved": False,
                    "feedback": "Correction rejected.",
                }
            ),
            config=config,
        )

        assert final_state["correction_status"] == "rejected"
        assert final_state["correction_controller_state"]["status"] == "rejected"
        assert final_state["correction_history"][0]["approval"] == "rejected"

    asyncio.run(run_test())
