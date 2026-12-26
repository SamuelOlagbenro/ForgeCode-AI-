from typing import Any, Literal, NotRequired, TypedDict

CorrectionStatus = Literal[
    "ready",
    "analyzing",
    "awaiting_approval",
    "approved",
    "rejected",
    "testing",
    "retry_ready",
    "completed",
    "exhausted",
    "failed",
]


class AgentState(TypedDict):
    """Shared state passed between ForgeAgent workflow nodes."""

    task: str

    target_path: str | None
    edit_mode: NotRequired[Literal["single", "multi"]]
    plan: dict[str, Any] | None

    proposal: dict[str, Any] | None
    edit_preview: dict[str, Any] | None
    edit_result: dict[str, Any] | None

    # Standalone command execution.
    execution_command: NotRequired[list[str] | None]
    execution_request: NotRequired[dict[str, Any] | None]
    execution_result: NotRequired[dict[str, Any] | None]

    # Autonomous testing workflow.
    run_tests: NotRequired[bool]
    test_discovery: NotRequired[dict[str, Any] | None]
    prepared_test_run: NotRequired[dict[str, Any] | None]
    test_result: NotRequired[dict[str, Any] | None]
    failure_analysis: NotRequired[dict[str, Any] | None]

    # Bounded self-correction workflow.
    correction_iteration: NotRequired[int]
    max_correction_iterations: NotRequired[int]
    correction_status: NotRequired[CorrectionStatus]
    failure_context: NotRequired[dict[str, Any] | None]
    correction_proposal: NotRequired[dict[str, Any] | None]
    correction_result: NotRequired[dict[str, Any] | None]
    correction_history: NotRequired[list[dict[str, Any]]]
    correction_feedback: NotRequired[str]
    correction_controller_state: NotRequired[dict[str, Any]]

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
        "discovering_tests",
        "preparing_tests",
        "awaiting_test_approval",
        "testing",
        "analyzing_tests",
        "completed",
        "rejected",
        "failed",
    ]

    feedback: str
    validation_errors: list[str]
    error: str | None
