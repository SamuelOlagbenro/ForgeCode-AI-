import pytest

from forgecode.agent.self_correction import (
    CorrectionAttempt,
    SelfCorrectionController,
    SelfCorrectionState,
)


def create_controller(max_iterations: int = 3) -> SelfCorrectionController:
    state = SelfCorrectionState(
        task="Fix failing unit tests",
        max_iterations=max_iterations,
    )
    return SelfCorrectionController(state)


def prepare_approved_correction(
    controller: SelfCorrectionController,
) -> None:
    controller.start_attempt()

    controller.record_failure_analysis(
        {
            "status": "analyzed",
            "findings": [{"category": "assertion"}],
        }
    )

    controller.submit_proposal(
        {"description": "Fix the failing assertion"}
    )

    controller.decide_approval("approved")


def test_initial_state() -> None:
    controller = create_controller()

    assert controller.state.status == "ready"
    assert controller.state.iteration == 0
    assert controller.state.max_iterations == 3
    assert controller.state.history == []


def test_start_attempt() -> None:
    controller = create_controller()

    attempt = controller.start_attempt()

    assert isinstance(attempt, CorrectionAttempt)
    assert attempt.iteration == 1
    assert controller.state.iteration == 1
    assert controller.state.status == "analyzing"


def test_records_failure_analysis() -> None:
    controller = create_controller()
    controller.start_attempt()

    analysis = {
        "status": "analyzed",
        "findings": [{"category": "assertion"}],
    }

    controller.record_failure_analysis(analysis)

    assert controller.state.failure_analysis == analysis
    assert controller.state.status == "awaiting_approval"


def test_rejects_empty_failure_analysis() -> None:
    controller = create_controller()
    controller.start_attempt()

    with pytest.raises(ValueError):
        controller.record_failure_analysis({})


def test_approval_requires_proposal() -> None:
    controller = create_controller()
    controller.start_attempt()

    controller.record_failure_analysis(
        {"status": "analyzed", "findings": []}
    )

    with pytest.raises(ValueError):
        controller.decide_approval("approved")


def test_approved_correction_can_be_tested() -> None:
    controller = create_controller()
    prepare_approved_correction(controller)

    assert controller.state.status == "approved"

    controller.start_testing()

    assert controller.state.status == "testing"


def test_rejected_correction_is_not_testable() -> None:
    controller = create_controller()
    controller.start_attempt()

    controller.record_failure_analysis(
        {"status": "analyzed", "findings": []}
    )

    controller.submit_proposal(
        {"description": "Proposed correction"}
    )

    controller.decide_approval("rejected")

    assert controller.state.status == "rejected"

    with pytest.raises(ValueError):
        controller.start_testing()


def test_successful_test_completes_workflow() -> None:
    controller = create_controller()
    prepare_approved_correction(controller)
    controller.start_testing()

    controller.record_test_result({"status": "passed"})

    assert controller.state.status == "completed"
    assert controller.state.history[-1].outcome == "passed"


def test_failed_test_allows_retry() -> None:
    controller = create_controller(max_iterations=2)

    prepare_approved_correction(controller)
    controller.start_testing()
    controller.record_test_result({"status": "failed"})

    assert controller.state.status == "retry_ready"

    controller.start_attempt()

    assert controller.state.iteration == 2
    assert controller.state.status == "analyzing"


def test_maximum_attempts_are_enforced() -> None:
    controller = create_controller(max_iterations=1)

    prepare_approved_correction(controller)
    controller.start_testing()
    controller.record_test_result({"status": "failed"})

    assert controller.state.status == "exhausted"

    with pytest.raises(ValueError):
        controller.start_attempt()


def test_cannot_start_attempt_twice_without_completion() -> None:
    controller = create_controller()
    controller.start_attempt()

    with pytest.raises(ValueError):
        controller.start_attempt()