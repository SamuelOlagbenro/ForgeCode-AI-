from pathlib import PurePosixPath, PureWindowsPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from forgecode.runtime.docker_executor import DockerExecutor
from forgecode.runtime.execution_schemas import (
    ExecutionRequest,
    ExecutionResult,
)
from forgecode.testing.discovery import TestDiscoveryResult
from forgecode.testing.result_parser import (
    ParsedTestResult,
    TestResultParser,
)


class PreparedTestRun(BaseModel):
    """Validated test execution request awaiting human approval."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["prepared", "rejected", "no_tests"]

    test_files: list[str] = Field(default_factory=list)
    total_test_files: int = Field(default=0, ge=0)

    execution_request: ExecutionRequest | None = None
    error: str | None = None


class TestRunResult(BaseModel):
    """Structured outcome of an isolated test run."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "succeeded",
        "failed",
        "timed_out",
        "rejected",
        "unavailable",
        "no_tests",
    ]

    test_files: list[str] = Field(default_factory=list)
    total_test_files: int = Field(default=0, ge=0)

    execution: ExecutionResult | None = None
    diagnostics: ParsedTestResult | None = None
    error: str | None = None


class TestRunner:
    """Prepare and execute discovered pytest files through Docker."""

    __test__ = False

    def __init__(
        self,
        executor: DockerExecutor,
        *,
        max_test_files: int = 200,
        timeout_seconds: int = 120,
        memory_limit_mb: int = 1024,
        cpu_limit: float = 1.0,
        max_output_bytes: int = 65536,
        result_parser: TestResultParser | None = None,
    ) -> None:
        if max_test_files < 1:
            raise ValueError("max_test_files must be positive.")

        self.executor = executor
        self.max_test_files = max_test_files
        self.timeout_seconds = timeout_seconds
        self.memory_limit_mb = memory_limit_mb
        self.cpu_limit = cpu_limit
        self.max_output_bytes = max_output_bytes
        self.result_parser = result_parser or TestResultParser()

    @staticmethod
    def _validate_test_paths(paths: list[str]) -> list[str]:
        """Validate relative Python test paths."""

        validated: list[str] = []
        seen: set[str] = set()

        for path in paths:
            if not isinstance(path, str) or not path:
                raise ValueError("Test paths must be non-empty strings.")

            normalized = PurePosixPath(path)
            windows_path = PureWindowsPath(path)

            if (
                normalized.is_absolute()
                or windows_path.is_absolute()
                or windows_path.drive
                or ".." in normalized.parts
                or ".." in windows_path.parts
                or "\\" in path
                or ":" in path
                or not path.casefold().endswith(".py")
                or str(normalized) != path
            ):
                raise ValueError(f"Invalid test path: {path}")

            if path in seen:
                raise ValueError(f"Duplicate test path: {path}")

            seen.add(path)
            validated.append(path)

        return validated

    def prepare(
        self,
        discovery: TestDiscoveryResult,
    ) -> PreparedTestRun:
        """Validate discovery and prepare a request without executing it."""

        try:
            paths = self._validate_test_paths(discovery.test_files)
        except ValueError as exc:
            return PreparedTestRun(
                status="rejected",
                error=str(exc),
            )

        if discovery.truncated:
            return PreparedTestRun(
                status="rejected",
                test_files=paths,
                total_test_files=len(paths),
                error=(
                    "Test discovery was truncated. "
                    "A complete test run cannot be guaranteed."
                ),
            )

        if len(paths) > self.max_test_files:
            return PreparedTestRun(
                status="rejected",
                test_files=paths,
                total_test_files=len(paths),
                error="The configured test-file limit was exceeded.",
            )

        if not paths:
            return PreparedTestRun(
                status="no_tests",
                error="No test files were discovered.",
            )

        if discovery.framework != "pytest":
            return PreparedTestRun(
                status="rejected",
                test_files=paths,
                total_test_files=len(paths),
                error="Only pytest discovery results are supported.",
            )

        try:
            request = ExecutionRequest(
                command=[
                    "pytest",
                    "-p",
                    "no:cacheprovider",
                    "-q",
                    "--basetemp=/tmp/forgecode-pytest",
                    *paths,
                ],
                timeout_seconds=self.timeout_seconds,
                memory_limit_mb=self.memory_limit_mb,
                cpu_limit=self.cpu_limit,
                max_output_bytes=self.max_output_bytes,
            )
        except ValueError as exc:
            return PreparedTestRun(
                status="rejected",
                test_files=paths,
                total_test_files=len(paths),
                error=str(exc),
            )

        return PreparedTestRun(
            status="prepared",
            test_files=paths,
            total_test_files=len(paths),
            execution_request=request,
        )

    async def execute(
        self,
        prepared: PreparedTestRun,
        discovery: TestDiscoveryResult,
    ) -> TestRunResult:
        """Execute a prepared request after explicit human approval."""

        if prepared.status != "prepared":
            return TestRunResult(
                status=prepared.status,
                test_files=prepared.test_files,
                total_test_files=prepared.total_test_files,
                error=prepared.error,
            )

        if prepared.execution_request is None:
            return TestRunResult(
                status="rejected",
                error="No prepared execution request is available.",
            )

        try:
            original_paths = self._validate_test_paths(
                discovery.test_files
            )

            prepared_paths = self._validate_test_paths(
                prepared.test_files
            )
        except ValueError as exc:
            return TestRunResult(
                status="rejected",
                error=f"Test request validation failed: {exc}",
            )

        if (
            discovery.truncated
            or discovery.framework != "pytest"
            or original_paths != prepared_paths
        ):
            return TestRunResult(
                status="rejected",
                error="The prepared test request does not match discovery.",
            )

        expected = self.prepare(discovery)

        if expected.status != "prepared":
            return TestRunResult(
                status="rejected",
                test_files=prepared_paths,
                total_test_files=len(prepared_paths),
                error="The original test discovery is no longer valid.",
            )

        expected_request = expected.execution_request

        if expected_request is None:
            return TestRunResult(
                status="rejected",
                test_files=prepared_paths,
                total_test_files=len(prepared_paths),
                error="The validated test execution request is missing.",
            )

        if (
            prepared.execution_request.model_dump()
            != expected_request.model_dump()
        ):
            return TestRunResult(
                status="rejected",
                test_files=prepared_paths,
                total_test_files=len(prepared_paths),
                error="The execution request differs from the validated request.",
            )

        try:
            execution = await self.executor.execute(
                prepared.execution_request
            )

            diagnostics = self.result_parser.parse(
                stdout=execution.stdout,
                stderr=execution.stderr,
            )

            return TestRunResult(
                status=execution.status,
                test_files=prepared_paths,
                total_test_files=len(prepared_paths),
                execution=execution,
                diagnostics=diagnostics,
                error=(
                    execution.stderr or "Test execution failed."
                    if execution.status != "succeeded"
                    else None
                ),
            )

        except Exception:
            return TestRunResult(
                status="unavailable",
                test_files=prepared_paths,
                total_test_files=len(prepared_paths),
                error="The isolated test execution could not be completed.",
            )

    async def run(
        self,
        discovery: TestDiscoveryResult,
    ) -> TestRunResult:
        """Backward-compatible convenience method."""

        prepared = self.prepare(discovery)

        return await self.execute(prepared, discovery)
