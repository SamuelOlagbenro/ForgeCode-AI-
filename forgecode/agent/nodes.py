from pathlib import Path
from typing import Any

from forgecode.agent.code_generator import (
    CodeEditGenerator,
    CodeGenerationError,
)
from forgecode.agent.correction_generator import (
    CorrectionGenerationError,
    CorrectionGenerator,
)
from forgecode.agent.failure_context import FailureContext, FailureContextBuilder
from forgecode.agent.multi_file_generator import MultiFileCodeGenerator
from forgecode.agent.planner import PlanningError, TaskPlanner
from forgecode.agent.schemas import TaskPlan
from forgecode.agent.self_correction import (
    SelfCorrectionController,
    SelfCorrectionState,
)
from forgecode.agent.state import AgentState
from forgecode.core.exceptions import (
    ApprovalRequiredError,
    WorkspaceError,
)
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.repository.context import RepositoryContextBuilder
from forgecode.repository.source_reader import RepositorySourceReader
from forgecode.runtime.command_validator import (
    CommandValidationError,
    CommandValidator,
)
from forgecode.runtime.docker_executor import DockerExecutor
from forgecode.runtime.execution_schemas import ExecutionRequest
from forgecode.testing.discovery import TestDiscovery, TestDiscoveryResult
from forgecode.testing.failure_analyzer import FailureAnalyzer
from forgecode.testing.runner import PreparedTestRun, TestRunner
from forgecode.tools.edit_schemas import FileEditProposal
from forgecode.tools.multi_file_schemas import MultiFileEditProposal


def create_agent_nodes(
    gateway: ModelGateway,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    """Create ForgeAgent workflow nodes."""

    repository_context_builder = (
        RepositoryContextBuilder(workspace_root) if workspace_root is not None else None
    )

    repository_source_reader = (
        RepositorySourceReader(workspace_root) if workspace_root is not None else None
    )

    planner = TaskPlanner(
        gateway,
        repository_context_builder=repository_context_builder,
        source_reader=repository_source_reader,
    )

    code_generator = (
        CodeEditGenerator(
            gateway,
            workspace_root,
            repository_context_builder=repository_context_builder,
            source_reader=repository_source_reader,
        )
        if workspace_root is not None
        else None
    )


    multi_file_generator = (
        MultiFileCodeGenerator(
            gateway,
            workspace_root,
            repository_context_builder=repository_context_builder,
            source_reader=repository_source_reader,
        )
        if workspace_root is not None
        else None
    )

    docker_executor = (
        DockerExecutor(workspace_root) if workspace_root is not None else None
    )

    test_discovery = (
        TestDiscovery(workspace_root) if workspace_root is not None else None
    )

    test_runner = (
        TestRunner(docker_executor)
        if docker_executor is not None
        else None
    )

    failure_analyzer = FailureAnalyzer()
    failure_context_builder = (
        FailureContextBuilder(repository_source_reader)
        if repository_source_reader is not None
        else None
    )

    correction_generator = (
        CorrectionGenerator(gateway, workspace_root)
        if workspace_root is not None
        else None
    )
    def restore_correction_controller(
        state: AgentState,
    ) -> SelfCorrectionController:
        """Restore the serializable correction controller from graph state."""

        controller_data = state.get("correction_controller_state")

        if isinstance(controller_data, dict):
            controller_state = SelfCorrectionState.model_validate(
                controller_data
            )
        else:
            controller_state = SelfCorrectionState(
                task=state["task"],
                max_iterations=state.get(
                    "max_correction_iterations",
                    3,
                ),
            )

        return SelfCorrectionController(controller_state)

    def serialize_correction_controller(
        controller: SelfCorrectionController,
    ) -> dict[str, Any]:
        """Serialize controller state for LangGraph persistence."""

        return controller.state.model_dump(mode="json")

    async def planning_node(state: AgentState) -> dict[str, Any]:
        """Generate an implementation plan using repository context."""

        try:
            plan = await planner.create_plan(state["task"])

            return {
                "plan": plan.model_dump(),
                "status": "validating",
                "validation_errors": [],
                "error": None,
            }

        except (PlanningError, ValueError) as exc:
            return {
                "plan": None,
                "status": "failed",
                "error": str(exc),
            }

    async def validation_node(state: AgentState) -> dict[str, Any]:
        """Validate the generated implementation plan."""

        plan = state.get("plan")

        if not plan:
            return {
                "status": "failed",
                "validation_errors": ["No implementation plan was generated."],
            }

        errors: list[str] = []

        if not plan.get("objective"):
            errors.append("Plan objective is missing.")

        steps = plan.get("steps", [])

        if not steps:
            errors.append("Implementation plan contains no steps.")

        for index, step in enumerate(steps, start=1):
            if not step.get("title"):
                errors.append(f"Step {index} has no title.")

            if not step.get("description"):
                errors.append(f"Step {index} has no description.")

        if errors:
            return {
                "status": "failed",
                "validation_errors": errors,
            }

        return {
            "status": "awaiting_approval",
            "validation_errors": [],
        }

    async def code_generation_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Generate a single-file or multi-file edit proposal."""

        plan_data = state.get("plan")

        if not plan_data:
            return {
                "status": "failed",
                "error": "An approved implementation plan is required.",
            }

        try:
            plan = TaskPlan.model_validate(plan_data)
            edit_mode = state.get("edit_mode", "single")

            if edit_mode == "multi":
                if multi_file_generator is None:
                    return {
                        "status": "failed",
                        "error": "Multi-file workspace configuration is unavailable.",
                    }

                proposal = await multi_file_generator.generate_proposal(
                    task=state["task"],
                    plan=plan,
                )

                preview = multi_file_generator.editor.preview(proposal)

                return {
                    "proposal": proposal.model_dump(),
                    "edit_preview": preview.model_dump(),
                    "status": "awaiting_edit_approval",
                    "error": None,
                }

            if code_generator is None:
                return {
                    "status": "failed",
                    "error": "Workspace configuration is required.",
                }

            target_path = state.get("target_path")

            if not target_path:
                return {
                    "status": "failed",
                    "error": "A target file is required for single-file editing.",
                }

            proposal = await code_generator.generate_proposal(
                task=state["task"],
                plan=plan,
                target_path=target_path,
            )

            preview = code_generator.file_editor.preview(proposal)

            return {
                "proposal": proposal.model_dump(),
                "edit_preview": preview,
                "status": "awaiting_edit_approval",
                "error": None,
            }

        except (CodeGenerationError, WorkspaceError, ValueError) as exc:
            return {
                "status": "failed",
                "error": str(exc),
            }

        except Exception:
            return {
                "status": "failed",
                "error": "ForgeAgent could not generate the proposed edits.",
            }
    async def apply_edit_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Apply approved single-file or multi-file edits."""

        proposal_data = state.get("proposal")

        if not proposal_data:
            return {
                "status": "failed",
                "error": "No file-edit proposal is available.",
            }

        try:
            edit_mode = state.get("edit_mode", "single")

            if edit_mode == "multi":
                if multi_file_generator is None:
                    return {
                        "status": "failed",
                        "error": "Multi-file workspace configuration is unavailable.",
                    }

                proposal = MultiFileEditProposal.model_validate(proposal_data)

                result = multi_file_generator.editor.apply(
                    proposal,
                    approved=True,
                )
                result_data = result.model_dump()

            else:
                if code_generator is None:
                    return {
                        "status": "failed",
                        "error": "Workspace configuration is unavailable.",
                    }

                proposal = FileEditProposal.model_validate(proposal_data)

                result = code_generator.file_editor.apply(
                    proposal,
                    approved=True,
                )
                result_data = result

            if state.get("run_tests", False):
                next_status = "discovering_tests"
            elif state.get("execution_command"):
                next_status = "preparing_execution"
            else:
                next_status = "completed"

            return {
                "edit_result": result_data,
                "status": next_status,
                "error": None,
            }

        except (
            ApprovalRequiredError,
            WorkspaceError,
            ValueError,
        ) as exc:
            return {
                "status": "failed",
                "error": str(exc),
            }

        except Exception:
            return {
                "status": "failed",
                "error": "ForgeRuntime could not apply the approved edits.",
            }
    async def execution_preparation_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Validate an execution request without running it."""

        if docker_executor is None:
            return {
                "status": "failed",
                "execution_request": None,
                "error": "Workspace configuration is required for execution.",
            }

        command = state.get("execution_command")

        if not command:
            return {
                "status": "completed",
                "execution_request": None,
                "error": None,
            }

        try:
            validated_command = CommandValidator.validate(command)

            request = ExecutionRequest(
                command=list(validated_command),
            )

            return {
                "execution_request": request.model_dump(),
                "status": "awaiting_execution_approval",
                "error": None,
            }

        except (CommandValidationError, ValueError) as exc:
            return {
                "status": "failed",
                "execution_request": None,
                "error": f"Execution request rejected: {exc}",
            }

    async def execution_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Execute a separately approved command in Docker."""

        if docker_executor is None:
            return {
                "status": "failed",
                "error": "Docker execution is unavailable.",
            }

        request_data = state.get("execution_request")

        if not request_data:
            return {
                "status": "failed",
                "error": "No approved execution request is available.",
            }

        try:
            request = ExecutionRequest.model_validate(request_data)

            result = await docker_executor.execute(request)

            result_data = result.model_dump()

            if result.status == "succeeded":
                return {
                    "execution_result": result_data,
                    "status": "completed",
                    "error": None,
                }

            return {
                "execution_result": result_data,
                "status": "failed",
                "error": (
                    result.stderr
                    or f"Docker execution ended with status: {result.status}."
                ),
            }

        except (ValueError, WorkspaceError) as exc:
            return {
                "status": "failed",
                "error": str(exc),
            }

        except Exception:
            return {
                "status": "failed",
                "error": "ForgeAgent could not complete Docker execution.",
            }

    async def test_discovery_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Discover repository tests without executing them."""

        if test_discovery is None:
            return {
                "status": "failed",
                "error": "Workspace configuration is required for test discovery.",
            }

        try:
            discovery = test_discovery.discover()

            return {
                "test_discovery": discovery.model_dump(),
                "status": "preparing_tests",
                "error": None,
            }

        except Exception:
            return {
                "status": "failed",
                "error": "ForgeAgent could not discover repository tests.",
            }

    async def test_preparation_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Prepare a test request without executing Docker."""

        if test_runner is None:
            return {
                "status": "failed",
                "error": "Docker test execution is unavailable.",
            }

        discovery_data = state.get("test_discovery")

        if not isinstance(discovery_data, dict):
            return {
                "status": "failed",
                "error": "No valid test discovery result is available.",
            }

        try:
            discovery = TestDiscoveryResult.model_validate(discovery_data)
            prepared = test_runner.prepare(discovery)

            if prepared.status == "prepared":
                return {
                    "prepared_test_run": prepared.model_dump(),
                    "status": "awaiting_test_approval",
                    "error": None,
                }

            if prepared.status == "no_tests":
                return {
                    "prepared_test_run": prepared.model_dump(),
                    "status": "completed",
                    "error": prepared.error,
                }

            return {
                "prepared_test_run": prepared.model_dump(),
                "status": "failed",
                "error": prepared.error,
            }

        except (ValueError, TypeError):
            return {
                "status": "failed",
                "error": "The test discovery result could not be validated.",
            }

    async def test_execution_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Execute tests only after explicit human approval."""

        if test_runner is None:
            return {
                "status": "failed",
                "error": "Docker test execution is unavailable.",
            }

        prepared_data = state.get("prepared_test_run")
        discovery_data = state.get("test_discovery")

        if not isinstance(prepared_data, dict):
            return {
                "status": "failed",
                "error": "No prepared test request is available.",
            }

        if not isinstance(discovery_data, dict):
            return {
                "status": "failed",
                "error": "No original test discovery result is available.",
            }

        try:
            prepared = PreparedTestRun.model_validate(prepared_data)
            discovery = TestDiscoveryResult.model_validate(discovery_data)

            result = await test_runner.execute(prepared, discovery)

            return {
                "test_result": result.model_dump(),
                "status": (
                    "analyzing_tests"
                    if result.diagnostics is not None
                    else "failed"
                ),
                "error": result.error,
            }

        except (ValueError, TypeError):
            return {
                "status": "failed",
                "error": "The prepared test request could not be validated.",
            }

        except Exception:
            return {
                "status": "failed",
                "error": "ForgeAgent could not execute the approved tests.",
            }

    async def test_analysis_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Analyze parsed test diagnostics without modifying source files."""

        result_data = state.get("test_result")

        if not isinstance(result_data, dict):
            return {
                "status": "failed",
                "error": "No test execution result is available for analysis.",
            }

        diagnostics_data = result_data.get("diagnostics")

        if not isinstance(diagnostics_data, dict):
            return {
                "status": "failed",
                "error": "No parsed test diagnostics are available.",
            }

        try:
            from forgecode.testing.result_parser import ParsedTestResult

            diagnostics = ParsedTestResult.model_validate(diagnostics_data)
            analysis = failure_analyzer.analyze(diagnostics)
            correction_controller = None
            controller_update: dict[str, Any] = {}
            attempt_history = state.get("correction_history", [])

            if state.get("correction_status") == "testing":
                controller_data = state.get("correction_controller_state")

                if not isinstance(controller_data, dict):
                    raise ValueError(
                        "Correction controller state is unavailable."
                    )

                correction_controller = restore_correction_controller(state)

                if correction_controller.state.status != "testing":
                    raise ValueError(
                        "Controller is not in the testing state."
                    )

                verified_status = diagnostics.status

                if (
                    verified_status == "succeeded"
                    and result_data.get("status") != "succeeded"
                ):
                    verified_status = "unknown"

                correction_controller.record_test_result({
                    "status": verified_status,
                    "summary": diagnostics.summary,
                    "total": diagnostics.total,
                    "passed": diagnostics.passed,
                    "failed": diagnostics.failed,
                    "errors": diagnostics.errors,
                    "skipped": diagnostics.skipped,
                    "failure_ids": [
                        failure.node_id
                        for failure in diagnostics.failures
                    ],
                    "collection_errors": diagnostics.collection_errors,
                })

                attempt_history = [
                    attempt.model_dump(mode="json")
                    for attempt in correction_controller.state.history
                ]

                controller_update = {
                    "correction_status": correction_controller.state.status,
                    "correction_iteration": correction_controller.state.iteration,
                    "max_correction_iterations": (
                        correction_controller.state.max_iterations
                    ),
                    "correction_history": attempt_history,
                    "correction_controller_state": (
                        serialize_correction_controller(correction_controller)
                    ),
                    "correction_feedback": (
                        correction_controller.state.final_summary or ""
                    ),
                }

            failure_context = None

            if (
                analysis.status == "analyzed"
                and failure_context_builder is not None
            ):
                history = attempt_history

                failure_context = failure_context_builder.build(
                    analysis.model_dump(),
                    previous_attempts=(
                        history if isinstance(history, list) else []
                    ),
                )

            successful = (
                result_data.get("status") == "succeeded"
                and diagnostics.status == "succeeded"
                and analysis.status == "no_failures"
            )

            if correction_controller is not None:
                successful = (
                    correction_controller.state.status == "completed"
                )

            return {
                "failure_analysis": analysis.model_dump(),
                "failure_context": (
                    failure_context.model_dump()
                    if failure_context is not None
                    else None
                ),
                "status": "completed" if successful else "failed",
                "error": None if successful else (
                    analysis.summary or "Test execution requires investigation."
                ),
                **controller_update,
            }

        except (ValueError, TypeError):
            return {
                "status": "failed",
                "error": "Test diagnostics could not be analyzed.",
            }

    async def correction_generation_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Generate a validated correction proposal without applying it."""

        if correction_generator is None:
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "Workspace configuration is unavailable."
                ),
            }

        failure_context_data = state.get("failure_context")

        if not isinstance(failure_context_data, dict):
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "No valid failure context is available."
                ),
            }

        try:
            controller = restore_correction_controller(state)

            if controller.state.status in {"ready", "retry_ready"}:
                controller.start_attempt()
            elif controller.state.status != "analyzing":
                raise ValueError(
                    "Controller is not ready to generate a correction."
                )

            analysis_data = state.get("failure_analysis")

            if not isinstance(analysis_data, dict):
                raise ValueError("Structured failure analysis is unavailable.")

            controller.record_failure_analysis(analysis_data)

            failure_context = FailureContext.model_validate(
                failure_context_data
            )

            result = await correction_generator.generate(
                failure_context
            )

            preview = correction_generator.editor.preview(
                result.proposal
            )

            proposal_data = {
                "diagnosis": result.diagnosis,
                "confidence": result.confidence,
                "proposal": result.proposal.model_dump(mode="json"),
                "tests_to_run": result.tests_to_run,
                "preview": preview.model_dump(mode="json"),
            }

            controller.submit_proposal(proposal_data)

            controller_state = serialize_correction_controller(controller)

            return {
                "correction_proposal": proposal_data,
                "correction_status": "awaiting_approval",
                "correction_iteration": controller.state.iteration,
                "max_correction_iterations": controller.state.max_iterations,
                "correction_history": [
                    attempt.model_dump(mode="json")
                    for attempt in controller.state.history
                ],
                "correction_controller_state": controller_state,
                "correction_feedback": "",
            }

        except (
            CorrectionGenerationError,
            ValueError,
            TypeError,
        ) as exc:
            return {
                "correction_status": "failed",
                "correction_feedback": str(exc),
            }

        except Exception:
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "ForgeAgent could not generate a correction proposal."
                ),
            }
    async def apply_correction_node(
        state: AgentState,
    ) -> dict[str, Any]:
        """Apply a correction only after explicit human approval."""

        if state.get("correction_status") != "approved":
            return {
                "correction_status": "rejected",
                "correction_feedback": (
                    "Correction application requires explicit approval."
                ),
                "status": "failed",
            }

        if correction_generator is None:
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "Workspace configuration is unavailable."
                ),
                "status": "failed",
            }

        correction_data = state.get("correction_proposal")

        if not isinstance(correction_data, dict):
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "No correction proposal is available."
                ),
                "status": "failed",
            }

        proposal_data = correction_data.get("proposal")

        if not isinstance(proposal_data, dict):
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "The correction proposal is invalid."
                ),
                "status": "failed",
            }

        try:
            controller = restore_correction_controller(state)

            if controller.state.status != "approved":
                raise ValueError(
                    "Controller has not recorded correction approval."
                )

            controller.start_testing()

            proposal = MultiFileEditProposal.model_validate(
                proposal_data
            )

            result = correction_generator.editor.apply(
                proposal,
                approved=True,
            )

            controller_state = serialize_correction_controller(controller)

            return {
                "correction_status": "testing",
                "correction_feedback": (
                    "Approved correction applied successfully."
                ),
                "correction_result": result.model_dump(mode="json"),
                "correction_controller_state": controller_state,
                "correction_history": [
                    attempt.model_dump(mode="json")
                    for attempt in controller.state.history
                ],
                "status": "discovering_tests",
                "error": None,
            }

        except (
            ApprovalRequiredError,
            WorkspaceError,
            ValueError,
            TypeError,
        ) as exc:
            return {
                "correction_status": "failed",
                "correction_feedback": str(exc),
                "status": "failed",
            }

        except Exception:
            return {
                "correction_status": "failed",
                "correction_feedback": (
                    "ForgeAgent could not apply the approved correction."
                ),
                "status": "failed",
            }
    return {
        "planning": planning_node,
        "validation": validation_node,
        "code_generation": code_generation_node,
        "apply_edit": apply_edit_node,
        "execution_preparation": execution_preparation_node,
        "execution": execution_node,
        "test_discovery": test_discovery_node,
        "test_preparation": test_preparation_node,
        "test_execution": test_execution_node,
        "test_analysis": test_analysis_node,
        "correction_generation": correction_generation_node,
        "apply_correction": apply_correction_node,
    }
