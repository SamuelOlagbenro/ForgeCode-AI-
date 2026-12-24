from typing import Annotated, Any, Protocol
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command

from forgecode.agent.schemas import TaskPlan
from forgecode.agent.state import AgentState
from forgecode.api.agent_schemas import (
    AgentApprovalRequest,
    AgentApprovalResponse,
    AgentTaskRequest,
    AgentTaskResponse,
)
from forgecode.api.dependencies import get_agent_graph


class AgentGraph(Protocol):
    """Interface required by the ForgeAgent API."""

    async def ainvoke(
        self,
        input: Any,
        config: RunnableConfig | None = None,
    ) -> Any: ...

    def get_state(self, config: RunnableConfig) -> Any: ...


router = APIRouter(prefix="/agent", tags=["Agent"])


def get_thread_config(thread_id: UUID) -> RunnableConfig:
    """Build LangGraph thread configuration."""

    return {
        "configurable": {
            "thread_id": str(thread_id),
        }
    }


def parse_plan(state: dict[str, Any]) -> TaskPlan | None:
    """Convert stored plan data into a validated schema."""

    plan = state.get("plan")

    if plan is None:
        return None

    return TaskPlan.model_validate(plan)


def build_approval_response(
    thread_id: UUID,
    state: dict[str, Any],
) -> AgentApprovalResponse:
    """Build a consistent response for either approval stage."""

    return AgentApprovalResponse(
        thread_id=thread_id,
        status=state["status"],
        plan=parse_plan(state),
        feedback=state.get("feedback", ""),
        edit_preview=state.get("edit_preview"),
        edit_result=state.get("edit_result"),
        execution_command=state.get("execution_command"),
        execution_result=state.get("execution_result"),
        error=state.get("error"),
    )


@router.post(
    "/tasks",
    response_model=AgentTaskResponse,
    status_code=201,
)
async def create_agent_task(
    request: AgentTaskRequest,
    graph: Annotated[AgentGraph, Depends(get_agent_graph)],
) -> AgentTaskResponse:
    """Generate an implementation plan and pause for approval."""

    thread_id = uuid4()
    config = get_thread_config(thread_id)

    initial_state: AgentState = {
        "task": request.task,
        "target_path": request.target_path,
        "edit_mode": request.edit_mode,
        "plan": None,
        "proposal": None,
        "edit_preview": None,
        "edit_result": None,
        "execution_command": request.execution_command,
        "execution_request": None,
        "execution_result": None,
        "status": "pending",
        "feedback": "",
        "validation_errors": [],
        "error": None,
    }

    try:
        state = await graph.ainvoke(
            initial_state,
            config=config,
        )

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="ForgeAgent could not process the task.",
        ) from exc

    return AgentTaskResponse(
        thread_id=thread_id,
        status=state["status"],
        plan=parse_plan(state),
        validation_errors=state.get("validation_errors", []),
        edit_preview=state.get("edit_preview"),
        execution_command=state.get("execution_command"),
        execution_result=state.get("execution_result"),
        error=state.get("error"),
    )


@router.post(
    "/tasks/{thread_id}/approval",
    response_model=AgentApprovalResponse,
)
async def approve_agent_plan(
    thread_id: UUID,
    request: AgentApprovalRequest,
    graph: Annotated[AgentGraph, Depends(get_agent_graph)],
) -> AgentApprovalResponse:
    """Resume the workflow after human plan approval."""

    config = get_thread_config(thread_id)

    snapshot = graph.get_state(config)

    if not snapshot.values:
        raise HTTPException(
            status_code=404,
            detail="ForgeAgent session was not found.",
        )

    if (
        snapshot.values.get("status") != "awaiting_approval"
        or "approval" not in snapshot.next
    ):
        raise HTTPException(
            status_code=409,
            detail="This session is not waiting for plan approval.",
        )

    try:
        state = await graph.ainvoke(
            Command(resume=request.model_dump()),
            config=config,
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Could not resume the ForgeAgent planning workflow.",
        ) from exc

    return build_approval_response(thread_id, state)


@router.post(
    "/tasks/{thread_id}/edit-approval",
    response_model=AgentApprovalResponse,
)
async def approve_agent_edit(
    thread_id: UUID,
    request: AgentApprovalRequest,
    graph: Annotated[AgentGraph, Depends(get_agent_graph)],
) -> AgentApprovalResponse:
    """Resume the workflow after human review of generated code."""

    config = get_thread_config(thread_id)

    snapshot = graph.get_state(config)

    if not snapshot.values:
        raise HTTPException(
            status_code=404,
            detail="ForgeAgent session was not found.",
        )

    if (
        snapshot.values.get("status") != "awaiting_edit_approval"
        or "edit_approval" not in snapshot.next
    ):
        raise HTTPException(
            status_code=409,
            detail="This session is not waiting for code-edit approval.",
        )

    try:
        state = await graph.ainvoke(
            Command(resume=request.model_dump()),
            config=config,
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Could not resume the ForgeRuntime editing workflow.",
        ) from exc

    return build_approval_response(thread_id, state)


@router.post(
    "/tasks/{thread_id}/execution-approval",
    response_model=AgentApprovalResponse,
)
async def approve_agent_execution(
    thread_id: UUID,
    request: AgentApprovalRequest,
    graph: Annotated[AgentGraph, Depends(get_agent_graph)],
) -> AgentApprovalResponse:
    """Resume Docker execution only after explicit human approval."""

    config = get_thread_config(thread_id)

    snapshot = graph.get_state(config)

    if not snapshot.values:
        raise HTTPException(
            status_code=404,
            detail="ForgeAgent session was not found.",
        )

    if (
        snapshot.values.get("status") != "awaiting_execution_approval"
        or "execution_approval" not in snapshot.next
    ):
        raise HTTPException(
            status_code=409,
            detail="This session is not waiting for execution approval.",
        )

    try:
        state = await graph.ainvoke(
            Command(resume=request.model_dump()),
            config=config,
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Could not resume the ForgeAgent execution workflow.",
        ) from exc

    return build_approval_response(thread_id, state)
