from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from forgecode.agent.nodes import create_agent_nodes
from forgecode.agent.self_correction import (
    SelfCorrectionController,
    SelfCorrectionState,
)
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

        if not isinstance(preview, dict):
            return {
                "status": "failed",
                "error": "No valid code-edit preview is available.",
            }

        proposal = state.get("proposal") or {}
        edit_mode = state.get("edit_mode", "single")

        if edit_mode == "multi":
            approval_payload = {
                "type": "multi_file_edit_approval",
                "message": "Review all proposed file changes before applying them.",
                "files": preview.get("files", []),
                "total_files": preview.get("total_files", 0),
                "changed_files": preview.get("changed_files", 0),
                "unchanged_files": preview.get("unchanged_files", 0),
            }
        else:
            approval_payload = {
                "type": "code_edit_approval",
                "message": "Review the proposed file changes before applying them.",
                "path": preview.get("path"),
                "diff": preview.get("diff"),
                "has_changes": preview.get("has_changes"),
                "reason": proposal.get("reason", ""),
            }

        decision = interrupt(approval_payload)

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

def create_correction_approval_node():
    """Pause until a human explicitly approves a generated correction."""

    async def correction_approval_node(
        state: AgentState,
    ) -> dict[str, Any]:
        correction = state.get("correction_proposal")

        if not isinstance(correction, dict):
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "No valid correction proposal is available."
                ),
            }

        preview = correction.get("preview")

        if not isinstance(preview, dict):
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "No valid correction preview is available."
                ),
            }

        decision = interrupt({
            "type": "correction_approval",
            "message": (
                "Review the AI-generated correction before applying it."
            ),
            "diagnosis": correction.get("diagnosis"),
            "confidence": correction.get("confidence"),
            "files": preview.get("files", []),
            "total_files": preview.get("total_files", 0),
            "tests_to_run": correction.get("tests_to_run", []),
        })

        if not isinstance(decision, dict):
            return {
                "correction_status": "rejected",
                "correction_feedback": (
                    "Invalid correction approval response."
                ),
            }

        approved = decision.get("approved")

        if not isinstance(approved, bool):
            return {
                "correction_status": "rejected",
                "correction_feedback": (
                    "Correction approval must be a boolean value."
                ),
            }

        controller_data = state.get("correction_controller_state")

        if not isinstance(controller_data, dict):
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "Correction controller state is unavailable."
                ),
            }

        try:
            controller_state = SelfCorrectionState.model_validate(
                controller_data
            )
            controller = SelfCorrectionController(controller_state)

            controller.decide_approval(
                "approved" if approved else "rejected"
            )

            return {
                "correction_status": controller.state.status,
                "correction_feedback": str(
                    decision.get("feedback", "")
                ),
                "correction_iteration": controller.state.iteration,
                "correction_history": [
                    attempt.model_dump(mode="json")
                    for attempt in controller.state.history
                ],
                "correction_controller_state": (
                    controller.state.model_dump(mode="json")
                ),
            }

        except (ValueError, TypeError):
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "The correction approval could not be recorded."
                ),
            }

    return correction_approval_node

def create_execution_approval_node():
    """Pause execution until a human approves the exact Docker command."""

    async def execution_approval_node(
        state: AgentState,
    ) -> dict[str, Any]:
        request = state.get("execution_request")

        if not isinstance(request, dict):
            return {
                "status": "failed",
                "error": "No execution request is available for approval.",
            }

        decision = interrupt(
            {
                "type": "execution_approval",
                "message": (
                    "Review and explicitly approve this command "
                    "before Docker execution."
                ),
                "command": request.get("command"),
                "working_directory": request.get(
                    "working_directory",
                    ".",
                ),
                "timeout_seconds": request.get("timeout_seconds", 60),
                "memory_limit_mb": request.get("memory_limit_mb", 512),
                "cpu_limit": request.get("cpu_limit", 1.0),
            }
        )

        if not isinstance(decision, dict):
            return {
                "status": "rejected",
                "feedback": "Invalid execution approval response.",
            }

        approved = decision.get("approved")

        if not isinstance(approved, bool):
            return {
                "status": "rejected",
                "feedback": "Execution approval must be a boolean value.",
            }

        return {
            "status": "executing" if approved else "rejected",
            "feedback": str(decision.get("feedback", "")),
        }

    return execution_approval_node


def create_test_approval_node():
    """Pause until a human approves the prepared test execution."""

    async def test_approval_node(state: AgentState) -> dict[str, Any]:
        prepared = state.get("prepared_test_run")

        if not isinstance(prepared, dict):
            return {
                "status": "failed",
                "error": "No prepared test request is available for approval.",
            }

        request = prepared.get("execution_request")

        if not isinstance(request, dict):
            return {
                "status": "failed",
                "error": "No valid test execution command is available.",
            }

        decision = interrupt({
            "type": "test_execution_approval",
            "message": "Review the discovered tests and approve execution.",
            "test_files": prepared.get("test_files", []),
            "total_test_files": prepared.get("total_test_files", 0),
            "command": request.get("command"),
            "timeout_seconds": request.get("timeout_seconds"),
            "memory_limit_mb": request.get("memory_limit_mb"),
            "cpu_limit": request.get("cpu_limit"),
        })

        if not isinstance(decision, dict):
            return {
                "status": "rejected",
                "feedback": "Invalid test approval response.",
            }

        approved = decision.get("approved")

        if not isinstance(approved, bool):
            return {
                "status": "rejected",
                "feedback": "Test approval must be a boolean value.",
            }

        return {
            "status": "testing" if approved else "rejected",
            "feedback": str(decision.get("feedback", "")),
        }

    return test_approval_node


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

    if state.get("edit_mode") == "multi" or state.get("target_path"):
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


def route_after_apply_edit(state: AgentState) -> str:
    """Route approved edits to testing or standalone execution."""

    if state["status"] == "discovering_tests":
        return "test_discovery"

    if state["status"] == "preparing_execution":
        return "execution_preparation"

    return END


def route_after_execution_preparation(state: AgentState) -> str:
    """Require a separate human approval before Docker execution."""

    if state["status"] == "awaiting_execution_approval":
        return "execution_approval"

    return END


def route_after_execution_approval(state: AgentState) -> str:
    """Execute only after an explicit positive approval."""

    if state["status"] == "executing":
        return "execution"

    return END


def route_after_test_discovery(state: AgentState) -> str:
    if state["status"] == "preparing_tests":
        return "test_preparation"
    return END


def route_after_test_preparation(state: AgentState) -> str:
    if state["status"] == "awaiting_test_approval":
        return "test_approval"
    return END


def route_after_test_approval(state: AgentState) -> str:
    if state["status"] == "testing":
        return "test_execution"
    return END


def route_after_test_execution(state: AgentState) -> str:
    if state["status"] == "analyzing_tests":
        return "test_analysis"
    return END


def route_after_test_analysis(state: AgentState) -> str:
    """Route only eligible failures into the bounded correction workflow."""

    failure_context = state.get("failure_context")
    failure_analysis = state.get("failure_analysis")

    if (
        state.get("status") != "failed"
        or not isinstance(failure_context, dict)
        or not isinstance(failure_analysis, dict)
        or failure_analysis.get("status") != "analyzed"
    ):
        return END

    controller_data = state.get("correction_controller_state")

    # Allow the first correction attempt when no controller exists yet.
    if not isinstance(controller_data, dict):
        if (
            state.get("correction_iteration", 0) == 0
            and not state.get("correction_history")
        ):
            return "correction_generation"

        return END

    iteration = controller_data.get("iteration")
    max_iterations = controller_data.get("max_iterations")

    if (
        controller_data.get("status") == "retry_ready"
        and state.get("correction_status") == "retry_ready"
        and isinstance(iteration, int)
        and isinstance(max_iterations, int)
        and iteration < max_iterations
    ):
        return "correction_generation"

    return END

def route_after_correction_generation(state: AgentState) -> str:
    """Require a valid correction proposal before human approval."""

    if (
        state.get("correction_status") == "awaiting_approval"
        and isinstance(state.get("correction_proposal"), dict)
    ):
        return "correction_approval"

    return END


def route_after_correction_approval(state: AgentState) -> str:
    """Allow application only after explicit human approval."""

    if state.get("correction_status") == "approved":
        return "apply_correction"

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

    builder.add_node(
        "execution_preparation",
        nodes["execution_preparation"],
    )

    builder.add_node(
        "execution_approval",
        create_execution_approval_node(),
    )

    builder.add_node(
        "execution",
        nodes["execution"],
    )

    builder.add_node("test_discovery", nodes["test_discovery"])
    builder.add_node("test_preparation", nodes["test_preparation"])
    builder.add_node("test_approval", create_test_approval_node())
    builder.add_node("test_execution", nodes["test_execution"])
    builder.add_node("test_analysis", nodes["test_analysis"])
    builder.add_node(
        "correction_generation",
        nodes["correction_generation"],
    )
    builder.add_node(
        "correction_approval",
        create_correction_approval_node(),
    )
    builder.add_node(
        "apply_correction",
        nodes["apply_correction"],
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

    builder.add_conditional_edges(
        "apply_edit",
        route_after_apply_edit,
        {
            "test_discovery": "test_discovery",
            "execution_preparation": "execution_preparation",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "execution_preparation",
        route_after_execution_preparation,
        {
            "execution_approval": "execution_approval",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "execution_approval",
        route_after_execution_approval,
        {
            "execution": "execution",
            END: END,
        },
    )

    builder.add_edge("execution", END)

    builder.add_conditional_edges(
        "test_discovery",
        route_after_test_discovery,
        {
            "test_preparation": "test_preparation",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "test_preparation",
        route_after_test_preparation,
        {
            "test_approval": "test_approval",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "test_approval",
        route_after_test_approval,
        {
            "test_execution": "test_execution",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "test_execution",
        route_after_test_execution,
        {
            "test_analysis": "test_analysis",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "test_analysis",
        route_after_test_analysis,
        {
            "correction_generation": "correction_generation",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "correction_generation",
        route_after_correction_generation,
        {
            "correction_approval": "correction_approval",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "correction_approval",
        route_after_correction_approval,
        {
            "apply_correction": "apply_correction",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "apply_correction",
        route_after_apply_edit,
        {
            "test_discovery": "test_discovery",
            "execution_preparation": "execution_preparation",
            END: END,
        },
    )

    if checkpointer is None:
        checkpointer = InMemorySaver()

    return builder.compile(checkpointer=checkpointer)
