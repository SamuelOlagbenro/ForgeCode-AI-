from typing import Any, Literal, TypedDict


class AgentState(TypedDict):
    """Shared state passed between ForgeAgent workflow nodes."""

    task: str

    target_path: str | None

    plan: dict[str, Any] | None

    proposal: dict[str, Any] | None

    edit_preview: dict[str, Any] | None

    edit_result: dict[str, Any] | None

    status: Literal[
        "pending",
        "planning",
        "validating",
        "awaiting_approval",
        "approved",
        "generating",
        "awaiting_edit_approval",
        "applying",
        "completed",
        "rejected",
        "failed",
    ]

    feedback: str

    validation_errors: list[str]

    error: str | None