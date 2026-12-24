from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from forgecode.agent.schemas import TaskPlan


class AgentTaskRequest(BaseModel):
    """Request to start a ForgeAgent planning session."""

    task: str = Field(
        min_length=5,
        max_length=10000,
    )

    edit_mode: Literal["single", "multi"] = Field(
        default="single",
        description="Choose single-file or multi-file editing mode.",
    )

    target_path: str | None = Field(
        default=None,
        min_length=1,
        max_length=1024,
        description="Optional workspace-relative file path to modify.",
    )

    execution_command: list[str] | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        description=(
            "Optional command to execute after the file changes "
            "have been separately approved."
        ),
    )

    @field_validator("execution_command")
    @classmethod
    def validate_execution_command(
        cls,
        command: list[str] | None,
    ) -> list[str] | None:
        """Apply basic input limits before command validation."""

        if command is None:
            return None

        for argument in command:
            if not argument or not argument.strip():
                raise ValueError("Execution command arguments cannot be empty.")

            if len(argument) > 4096:
                raise ValueError("An execution command argument is too long.")

            if any(
                ord(character) < 32 or ord(character) == 127 for character in argument
            ):
                raise ValueError("Control characters are not permitted.")

        total_length = sum(map(len, command)) + len(command) - 1

        if total_length > 8192:
            raise ValueError("Execution command exceeds the maximum length.")

        return command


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
        "awaiting_execution_approval",
        "completed",
        "rejected",
        "failed",
    ]

    plan: TaskPlan | None = None

    validation_errors: list[str] = Field(default_factory=list)

    edit_preview: dict[str, Any] | None = None

    execution_command: list[str] | None = None

    execution_result: dict[str, Any] | None = None

    error: str | None = None


class AgentApprovalResponse(BaseModel):
    """Response after a human approval decision."""

    thread_id: UUID

    status: Literal[
        "approved",
        "awaiting_edit_approval",
        "awaiting_execution_approval",
        "completed",
        "rejected",
        "failed",
    ]

    plan: TaskPlan | None = None

    feedback: str = ""

    edit_preview: dict[str, Any] | None = None

    edit_result: dict[str, Any] | None = None

    execution_command: list[str] | None = None

    execution_result: dict[str, Any] | None = None

    error: str | None = None
