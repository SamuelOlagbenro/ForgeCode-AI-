from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from forgecode.agent.nodes import create_agent_nodes
from forgecode.agent.state import AgentState
from forgecode.model_gateway.gateway import ModelGateway


def create_approval_node():
    """Pause execution until a human reviews the generated plan."""

    async def approval_node(state: AgentState) -> dict[str, Any]:
        decision = interrupt(
            {
                "message": "Review the implementation plan before approval.",
                "plan": state["plan"],
            }
        )

        if not isinstance(decision, dict):
            return {
                "status": "rejected",
                "feedback": "Invalid approval response.",
            }

        approved = decision.get("approved")

        if not isinstance(approved, bool):
            return {
                "status": "rejected",
                "feedback": "Approval must be a boolean value.",
            }

        return {
            "status": "approved" if approved else "rejected",
            "feedback": str(decision.get("feedback", "")),
        }

    return approval_node


def route_after_planning(state: AgentState) -> str:
    """Determine whether planning succeeded."""

    if state["status"] == "validating":
        return "validation"

    return END


def route_after_validation(state: AgentState) -> str:
    """Determine whether the plan passed validation."""

    if state["status"] == "awaiting_approval":
        return "approval"

    return END


def create_agent_graph(
    gateway: ModelGateway,
    checkpointer: Any | None = None,
):
    """Build and compile the ForgeAgent LangGraph workflow."""

    nodes = create_agent_nodes(gateway)

    builder = StateGraph(AgentState)

    builder.add_node("planning", nodes["planning"])
    builder.add_node("validation", nodes["validation"])
    builder.add_node("approval", create_approval_node())

    builder.add_edge(START, "planning")

    builder.add_conditional_edges(
        "planning",
        route_after_planning,
        {
            "validation": "validation",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "validation",
        route_after_validation,
        {
            "approval": "approval",
            END: END,
        },
    )

    builder.add_edge("approval", END)

    if checkpointer is None:
        checkpointer = InMemorySaver()

    return builder.compile(checkpointer=checkpointer)