import asyncio
import json

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from forgecode.agent.graph import create_agent_graph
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