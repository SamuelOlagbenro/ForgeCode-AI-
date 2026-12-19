from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from forgecode.agent.schemas import TaskPlan


class AgentTaskRequest(BaseModel):
    """Request to start a ForgeAgent planning session."""

    task: str = Field(
        min_length=5,
        max_length=10000,
    )

    target_path: str | None = Field(
        default=None,
        min_length=1,
        max_length=1024,
        description=(
            "Optional workspace-relative file path to modify."
        ),
    )


class AgentApprovalRequest(BaseModel):
    """Human approval decision."""

    approved: bool

    feedback: str = Field(
        default="",
        max_length=2000,
    )


class AgentTaskResponse(BaseModel):
    """Response containing the generated task plan."""

    thread_id: UUID

    status: Literal[
        "awaiting_approval",
        "awaiting_edit_approval",
        "completed",
        "rejected",
        "failed",
    ]

    plan: TaskPlan | None = None

    validation_errors: list[str] = Field(default_factory=list)

    edit_preview: dict[str, Any] | None = None

    error: str | None = None


class AgentApprovalResponse(BaseModel):
    """Response after a human approval decision."""

    thread_id: UUID

    status: Literal[
        "approved",
        "awaiting_edit_approval",
        "completed",
        "rejected",
        "failed",
    ]

    plan: TaskPlan | None = None

    feedback: str = ""

    edit_preview: dict[str, Any] | None = None

    edit_result: dict[str, Any] | None = None

    error: str | None = None