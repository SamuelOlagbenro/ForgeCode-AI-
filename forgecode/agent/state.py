from typing import Any, Literal, NotRequired, TypedDict


class AgentState(TypedDict):
    """Shared state passed between ForgeAgent workflow nodes."""

    task: str

    target_path: str | None
    edit_mode: NotRequired[Literal["single", "multi"]]
    plan: dict[str, Any] | None

    proposal: dict[str, Any] | None

    edit_preview: dict[str, Any] | None

    edit_result: dict[str, Any] | None

    execution_command: NotRequired[list[str] | None]

    execution_request: NotRequired[dict[str, Any] | None]

    execution_result: NotRequired[dict[str, Any] | None]

    status: Literal[
        "pending",
        "planning",
        "validating",
        "awaiting_approval",
        "approved",
        "generating",
        "awaiting_edit_approval",
        "applying",
        "preparing_execution",
        "awaiting_execution_approval",
        "executing",
        "completed",
        "rejected",
        "failed",
    ]

    feedback: str

    validation_errors: list[str]

    error: str | None
