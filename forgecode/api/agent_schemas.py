from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from forgecode.agent.schemas import TaskPlan


class AgentTaskRequest(BaseModel):
    """Request to start a ForgeAgent planning session."""

    task: str = Field(min_length=5, max_length=10000)


class AgentApprovalRequest(BaseModel):
    """Human approval decision."""

    approved: bool
    feedback: str = Field(default="", max_length=2000)


class AgentTaskResponse(BaseModel):
    """Response containing the generated task plan."""

    thread_id: UUID

    status: Literal["awaiting_approval", "failed"]

    plan: TaskPlan | None = None

    validation_errors: list[str] = Field(default_factory=list)

    error: str | None = None


class AgentApprovalResponse(BaseModel):
    """Response after human plan review."""

    thread_id: UUID

    status: Literal["approved", "rejected", "failed"]

    plan: TaskPlan | None = None

    feedback: str = ""

    error: str | None = None