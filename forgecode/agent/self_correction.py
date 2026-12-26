from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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

ApprovalDecision = Literal["pending", "approved", "rejected"]


class CorrectionAttempt(BaseModel):
    """Records one autonomous correction attempt."""

    model_config = ConfigDict(extra="forbid")

    iteration: int = Field(ge=1)
    failure_analysis: dict | None = None
    proposal: dict | None = None
    approval: ApprovalDecision = "pending"
    test_result: dict | None = None
    outcome: Literal[
        "pending",
        "passed",
        "failed",
        "rejected",
    ] = "pending"


class SelfCorrectionState(BaseModel):
    """Tracks the lifecycle of a self-correction workflow."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    task: str = Field(min_length=1)
    max_iterations: int = Field(default=3, ge=1, le=5)
    iteration: int = Field(default=0, ge=0)
    status: CorrectionStatus = "ready"

    failure_analysis: dict | None = None
    correction_proposal: dict | None = None

    history: list[CorrectionAttempt] = Field(default_factory=list)
    final_summary: str | None = None


class SelfCorrectionController:
    """Controls bounded, approval-gated correction attempts."""

    def __init__(self, state: SelfCorrectionState) -> None:
        self.state = state

    def start_attempt(self) -> CorrectionAttempt:
        """Start a new correction attempt within the configured limit."""

        if self.state.status not in {"ready", "retry_ready"}:
            raise ValueError(
                f"Cannot start an attempt while status is "
                f"'{self.state.status}'."
            )

        if self.state.iteration >= self.state.max_iterations:
            self.state.status = "exhausted"
            self.state.final_summary = (
                "Maximum correction attempts reached."
            )
            raise ValueError("Maximum correction attempts reached.")

        self.state.iteration += 1
        self.state.failure_analysis = None
        self.state.correction_proposal = None

        attempt = CorrectionAttempt(iteration=self.state.iteration)
        self.state.history.append(attempt)
        self.state.status = "analyzing"

        return attempt

    def record_failure_analysis(
        self,
        analysis: dict,
    ) -> None:
        """Record structured failure analysis for the active attempt."""

        if self.state.status != "analyzing":
            raise ValueError("No active analysis stage.")

        if not analysis:
            raise ValueError("Failure analysis cannot be empty.")

        attempt = self._active_attempt()
        attempt.failure_analysis = analysis

        self.state.failure_analysis = analysis
        self.state.status = "awaiting_approval"

    def submit_proposal(self, proposal: dict) -> None:
        """Attach a proposed correction to the active attempt."""

        if self.state.status != "awaiting_approval":
            raise ValueError("Correction proposal is not currently expected.")

        if not proposal:
            raise ValueError("Correction proposal cannot be empty.")

        attempt = self._active_attempt()
        attempt.proposal = proposal

        self.state.correction_proposal = proposal

    def decide_approval(
        self,
        decision: Literal["approved", "rejected"],
    ) -> None:
        """Record an explicit human approval decision."""

        if self.state.status != "awaiting_approval":
            raise ValueError("No correction is awaiting approval.")

        attempt = self._active_attempt()

        if attempt.proposal is None:
            raise ValueError("Cannot approve a missing correction proposal.")

        attempt.approval = decision

        if decision == "approved":
            self.state.status = "approved"
        else:
            attempt.outcome = "rejected"
            self.state.status = "rejected"
            self.state.final_summary = (
                "Correction proposal rejected by the human reviewer."
            )

    def start_testing(self) -> None:
        """Move an approved correction into the testing stage."""

        if self.state.status != "approved":
            raise ValueError("Only approved corrections can be tested.")

        self.state.status = "testing"

    def record_test_result(self, result: dict) -> None:
        """Record the result of testing an approved correction."""

        if self.state.status != "testing":
            raise ValueError("No correction is currently being tested.")

        if not result:
            raise ValueError("Test result cannot be empty.")

        attempt = self._active_attempt()
        attempt.test_result = result

        test_status = result.get("status")

        if test_status in {"passed", "success", "succeeded"}:
            attempt.outcome = "passed"
            self.state.status = "completed"
            self.state.final_summary = (
                "Correction passed its verification tests."
            )

        elif test_status in {"failed", "failure", "error", "collection_error"}:
            attempt.outcome = "failed"

            if self.state.iteration >= self.state.max_iterations:
                self.state.status = "exhausted"
                self.state.final_summary = (
                    "Maximum correction attempts reached without success."
                )
            else:
                self.state.status = "retry_ready"

        elif test_status == "unknown":
            attempt.outcome = "failed"
            self.state.status = "failed"
            self.state.final_summary = (
                "Test verification was inconclusive. "
                "Automatic correction has been stopped."
            )

        else:
            raise ValueError(
                f"Unsupported test result status: {test_status!r}"
            )

    def _active_attempt(self) -> CorrectionAttempt:
        """Return the most recent correction attempt."""

        if not self.state.history:
            raise ValueError("No correction attempt exists.")

        return self.state.history[-1]