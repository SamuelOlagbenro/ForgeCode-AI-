from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from forgecode.agent.nodes import create_agent_nodes
from forgecode.agent.state import AgentState
from forgecode.model_gateway.gateway import ModelGateway


def create_plan_approval_node():
    """Pause execution until a human approves the implementation plan."""

    async def approval_node(state: AgentState) -> dict[str, Any]:
        decision = interrupt(
            {
                "type": "plan_approval",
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


def create_edit_approval_node():
    """Pause execution until a human approves the proposed code changes."""

    async def edit_approval_node(
        state: AgentState,
    ) -> dict[str, Any]:
        preview = state.get("edit_preview")

        if not preview:
            return {
                "status": "failed",
                "error": "No code-edit preview is available.",
            }

        proposal = state.get("proposal") or {}

        decision = interrupt(
            {
                "type": "code_edit_approval",
                "message": (
                    "Review the proposed file changes before applying them."
                ),
                "path": preview["path"],
                "diff": preview["diff"],
                "has_changes": preview["has_changes"],
                "reason": proposal.get("reason", ""),
            }
        )

        if not isinstance(decision, dict):
            return {
                "status": "rejected",
                "feedback": "Invalid code-edit approval response.",
            }

        approved = decision.get("approved")

        if not isinstance(approved, bool):
            return {
                "status": "rejected",
                "feedback": "Code-edit approval must be a boolean value.",
            }

        return {
            "status": "applying" if approved else "rejected",
            "feedback": str(decision.get("feedback", "")),
        }

    return edit_approval_node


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


def route_after_plan_approval(state: AgentState) -> str:
    """Continue to code generation only after plan approval."""

    if state["status"] != "approved":
        return END

    if state.get("target_path"):
        return "code_generation"

    return END


def route_after_code_generation(state: AgentState) -> str:
    """Determine whether code generation produced a reviewable proposal."""

    if state["status"] == "awaiting_edit_approval":
        return "edit_approval"

    return END


def route_after_edit_approval(state: AgentState) -> str:
    """Apply edits only after explicit human approval."""

    if state["status"] == "applying":
        return "apply_edit"

    return END


def create_agent_graph(
    gateway: ModelGateway,
    checkpointer: Any | None = None,
    workspace_root: Path | None = None,
):
    """Build and compile the ForgeAgent LangGraph workflow."""

    nodes = create_agent_nodes(
        gateway,
        workspace_root=workspace_root,
    )

    builder = StateGraph(AgentState)

    builder.add_node("planning", nodes["planning"])
    builder.add_node("validation", nodes["validation"])
    builder.add_node(
        "approval",
        create_plan_approval_node(),
    )
    builder.add_node(
        "code_generation",
        nodes["code_generation"],
    )
    builder.add_node(
        "edit_approval",
        create_edit_approval_node(),
    )
    builder.add_node(
        "apply_edit",
        nodes["apply_edit"],
    )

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

    builder.add_conditional_edges(
        "approval",
        route_after_plan_approval,
        {
            "code_generation": "code_generation",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "code_generation",
        route_after_code_generation,
        {
            "edit_approval": "edit_approval",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "edit_approval",
        route_after_edit_approval,
        {
            "apply_edit": "apply_edit",
            END: END,
        },
    )

    builder.add_edge("apply_edit", END)

    if checkpointer is None:
        checkpointer = InMemorySaver()

    return builder.compile(checkpointer=checkpointer)