from typing import Any, Literal, TypedDict


class AgentState(TypedDict):
    """Shared state passed between ForgeAgent graph nodes."""

    task: str
    plan: dict[str, Any] | None

    status: Literal[
        "pending",
        "planning",
        "validating",
        "awaiting_approval",
        "approved",
        "rejected",
        "failed",
    ]

    feedback: str
    validation_errors: list[str]
    error: str | None