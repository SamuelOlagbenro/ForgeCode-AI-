from pathlib import Path
from typing import Any

from forgecode.agent.code_generator import (
    CodeEditGenerator,
    CodeGenerationError,
)
from forgecode.agent.planner import PlanningError, TaskPlanner
from forgecode.agent.schemas import TaskPlan
from forgecode.agent.state import AgentState
from forgecode.core.exceptions import (
    ApprovalRequiredError,
    WorkspaceError,
)
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.repository.context import RepositoryContextBuilder
from forgecode.repository.source_reader import RepositorySourceReader
from forgecode.runtime.command_validator import (
    CommandValidationError,
    CommandValidator,
)
from forgecode.runtime.docker_executor import DockerExecutor
from forgecode.runtime.execution_schemas import ExecutionRequest
from forgecode.tools.edit_schemas import FileEditProposal


def create_agent_nodes(
    gateway: ModelGateway,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    """Create ForgeAgent workflow nodes."""

    repository_context_builder = (
        RepositoryContextBuilder(workspace_root) if workspace_root is not None else None
    )

    repository_source_reader = (
        RepositorySourceReader(workspace_root) if workspace_root is not None else None
    )

    planner = TaskPlanner(
        gateway,
        repository_context_builder=repository_context_builder,
        source_reader=repository_source_reader,
    )

    code_generator = (
        CodeEditGenerator(
            gateway,
            workspace_root,
            repository_context_builder=repository_context_builder,
            source_reader=repository_source_reader,
        )
        if workspace_root is not None
        else None
    )

    docker_executor = (
        DockerExecutor(workspace_root) if workspace_root is not None else None
    )

    async def planning_node(state: AgentState) -> dict[str, Any]:
        """Generate an implementation plan using repository context."""

        try:
            plan = await planner.create_plan(state["task"])

            return {
                "plan": plan.model_dump(),
                "status": "validating",
                "validation_errors": [],
                "error": None,
            }

        except (PlanningError, ValueError) as exc:
            return {
                "plan": None,
                "status": "failed",
                "error": str(exc),
            }

    async def validation_node(state: AgentState) -> dict[str, Any]:
        """Validate the generated implementation plan."""

        plan = state.get("plan")

        if not plan:
            return {
                "status": "failed",
                "validation_errors": ["No implementation plan was generated."],
            }

        errors: list[str] = []

        if not plan.get("objective"):
            errors.append("Plan objective is missing.")

        steps = plan.get("steps", [])

        if not steps:
            errors.append("Implementation plan contains no steps.")

        for index, step in enumerate(steps, start=1):
            if not step.get("title"):
                errors.append(f"Step {index} has no title.")

            if not step.get("description"):
                errors.append(f"Step {index} has no description.")

        if errors:
            return {
                "status": "failed",
                "validation_errors": errors,
            }

        return {
            "status": "awaiting_approval",
            "validation_errors": [],
        }

    async def code_generation_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Generate a file-edit proposal and its preview."""

        if code_generator is None:
            return {
                "status": "failed",
                "error": ("Workspace configuration is required for code generation."),
            }

        target_path = state.get("target_path")
        plan_data = state.get("plan")

        if not target_path or not plan_data:
            return {
                "status": "failed",
                "error": (
                    "A target file and approved implementation plan are required."
                ),
            }

        try:
            plan = TaskPlan.model_validate(plan_data)

            proposal = await code_generator.generate_proposal(
                task=state["task"],
                plan=plan,
                target_path=target_path,
            )

            preview = code_generator.file_editor.preview(proposal)

            return {
                "proposal": proposal.model_dump(),
                "edit_preview": preview,
                "status": "awaiting_edit_approval",
                "error": None,
            }

        except (
            CodeGenerationError,
            WorkspaceError,
            ValueError,
        ) as exc:
            return {
                "status": "failed",
                "error": str(exc),
            }

        except Exception:
            return {
                "status": "failed",
                "error": "ForgeAgent could not generate the file edit.",
            }

    async def apply_edit_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Apply a proposed file edit after human approval."""

        if code_generator is None:
            return {
                "status": "failed",
                "error": "Workspace configuration is unavailable.",
            }

        proposal_data = state.get("proposal")

        if not proposal_data:
            return {
                "status": "failed",
                "error": "No file-edit proposal is available.",
            }

        try:
            proposal = FileEditProposal.model_validate(proposal_data)

            result = code_generator.file_editor.apply(
                proposal,
                approved=True,
            )

            next_status = (
                "preparing_execution" if state.get("execution_command") else "completed"
            )

            return {
                "edit_result": result,
                "status": next_status,
                "error": None,
            }

        except (
            ApprovalRequiredError,
            WorkspaceError,
            ValueError,
        ) as exc:
            return {
                "status": "failed",
                "error": str(exc),
            }

        except Exception:
            return {
                "status": "failed",
                "error": "ForgeRuntime could not apply the approved edit.",
            }

    async def execution_preparation_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Validate an execution request without running it."""

        if docker_executor is None:
            return {
                "status": "failed",
                "execution_request": None,
                "error": "Workspace configuration is required for execution.",
            }

        command = state.get("execution_command")

        if not command:
            return {
                "status": "completed",
                "execution_request": None,
                "error": None,
            }

        try:
            validated_command = CommandValidator.validate(command)

            request = ExecutionRequest(
                command=list(validated_command),
            )

            return {
                "execution_request": request.model_dump(),
                "status": "awaiting_execution_approval",
                "error": None,
            }

        except (CommandValidationError, ValueError) as exc:
            return {
                "status": "failed",
                "execution_request": None,
                "error": f"Execution request rejected: {exc}",
            }

    async def execution_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Execute a separately approved command in Docker."""

        if docker_executor is None:
            return {
                "status": "failed",
                "error": "Docker execution is unavailable.",
            }

        request_data = state.get("execution_request")

        if not request_data:
            return {
                "status": "failed",
                "error": "No approved execution request is available.",
            }

        try:
            request = ExecutionRequest.model_validate(request_data)

            result = await docker_executor.execute(request)

            result_data = result.model_dump()

            if result.status == "succeeded":
                return {
                    "execution_result": result_data,
                    "status": "completed",
                    "error": None,
                }

            return {
                "execution_result": result_data,
                "status": "failed",
                "error": (
                    result.stderr
                    or f"Docker execution ended with status: {result.status}."
                ),
            }

        except (ValueError, WorkspaceError) as exc:
            return {
                "status": "failed",
                "error": str(exc),
            }

        except Exception:
            return {
                "status": "failed",
                "error": "ForgeAgent could not complete Docker execution.",
            }

    return {
        "planning": planning_node,
        "validation": validation_node,
        "code_generation": code_generation_node,
        "apply_edit": apply_edit_node,
        "execution_preparation": execution_preparation_node,
        "execution": execution_node,
    }
