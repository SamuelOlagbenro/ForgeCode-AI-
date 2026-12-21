import asyncio
import subprocess
import time
import uuid
from pathlib import Path

from forgecode.core.exceptions import WorkspaceError
from forgecode.runtime.command_validator import (
    CommandValidationError,
    CommandValidator,
)
from forgecode.runtime.execution_schemas import (
    ExecutionRequest,
    ExecutionResult,
)
from forgecode.runtime.sandbox import WorkspaceBoundary
from forgecode.runtime.workspace_snapshot import WorkspaceSnapshotBuilder


class DockerExecutor:
    """Execute allowlisted commands inside restricted Docker containers."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        image: str = "forgecode-runner:py312",
        docker_executable: str = "docker",
    ) -> None:
        if not image or not image[0].isalnum():
            raise ValueError("A valid Docker image name is required.")

        if any(not (char.isalnum() or char in "._/:@-") for char in image):
            raise ValueError("Docker image name contains invalid characters.")

        if not docker_executable:
            raise ValueError("Docker executable cannot be empty.")

        self.boundary = WorkspaceBoundary(workspace_root)
        self.snapshot_builder = WorkspaceSnapshotBuilder(self.boundary.root)
        self.image = image
        self.docker_executable = docker_executable

    async def _read_limited(
        self,
        stream: asyncio.StreamReader,
        budget: list[int],
    ) -> tuple[bytes, bool]:
        """Drain a process stream while respecting a shared output limit."""

        chunks: list[bytes] = []
        truncated = False

        while True:
            chunk = await stream.read(8192)

            if not chunk:
                break

            remaining = budget[0]
            accepted = chunk[:remaining]

            if accepted:
                chunks.append(accepted)
                budget[0] = remaining - len(accepted)

            if len(accepted) < len(chunk):
                truncated = True

        return b"".join(chunks), truncated

    async def _run_control_command(
        self,
        *arguments: str,
    ) -> None:
        """Run a bounded Docker cleanup command."""

        process = await asyncio.create_subprocess_exec(
            self.docker_executable,
            *arguments,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

        try:
            await asyncio.wait_for(
                process.wait(),
                timeout=5,
            )
        except TimeoutError:
            process.kill()
            await process.wait()

    async def _cleanup_container(self, name: str) -> None:
        """Stop and remove a container after a timeout or cancellation."""

        for arguments in (
            ("kill", name),
            ("rm", "--force", name),
        ):
            try:
                await self._run_control_command(*arguments)
            except (OSError, subprocess.SubprocessError):
                # Cleanup is best-effort if the Docker engine is unavailable.
                continue

    async def _terminate_cli(
        self,
        process: asyncio.subprocess.Process,
    ) -> None:
        """Terminate the local Docker CLI process safely."""

        if process.returncode is not None:
            return

        process.terminate()

        try:
            await asyncio.wait_for(
                process.wait(),
                timeout=2,
            )
        except TimeoutError:
            process.kill()
            await process.wait()

    def _resolve_working_directory(
        self,
        relative_path: str,
    ) -> tuple[Path, str]:
        """Resolve an existing working directory within the workspace."""

        directory = self.boundary.resolve_path(
            relative_path,
            must_exist=True,
            allow_root=True,
        )

        if not directory.is_dir():
            raise WorkspaceError("Execution working directory must be a directory.")

        relative = directory.relative_to(self.boundary.root).as_posix()

        container_directory = (
            "/workspace" if relative == "." else f"/workspace/{relative}"
        )

        return directory, container_directory

    def _build_docker_arguments(
        self,
        request: ExecutionRequest,
        command: tuple[str, ...],
        container_directory: str,
        container_name: str,
        snapshot_root: Path | None = None,
    ) -> list[str]:
        """Construct Docker arguments without invoking a shell."""

        memory = f"{request.memory_limit_mb}m"
        cpus = f"{request.cpu_limit:g}"

        return [
            "run",
            "--rm",
            "--pull=never",
            f"--name={container_name}",
            "--label=org.forgecode.managed=true",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--pids-limit=128",
            f"--memory={memory}",
            f"--memory-swap={memory}",
            f"--cpus={cpus}",
            "--shm-size=64m",
            "--ulimit=nofile=1024:1024",
            "--user=65532:65532",
            "--init",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m",
            "--env=HOME=/tmp",
            "--env=TMPDIR=/tmp",
            "--env=PYTHONDONTWRITEBYTECODE=1",
            f"--workdir={container_directory}",
            (
                "--mount=type=bind,"
                f"source={snapshot_root or self.boundary.root},"
                "target=/workspace,readonly"
            ),
            self.image,
            *command,
        ]

    async def execute(
        self,
        request: ExecutionRequest,
    ) -> ExecutionResult:
        """Execute an allowlisted command against a sanitized snapshot."""

        started = time.monotonic()
        command = request.command

        try:
            validated_command = CommandValidator.validate(command)
        except CommandValidationError as exc:
            return ExecutionResult(
                status="rejected",
                stderr=str(exc),
                duration_seconds=time.monotonic() - started,
                command=command,
            )

        try:
            original_directory, container_directory = self._resolve_working_directory(
                request.working_directory
            )
        except WorkspaceError as exc:
            return ExecutionResult(
                status="rejected",
                stderr=str(exc),
                duration_seconds=time.monotonic() - started,
                command=command,
            )

        try:
            # Keep the snapshot alive until execution and container cleanup
            # have completely finished.
            with self.snapshot_builder.create() as snapshot:
                snapshot_root = snapshot["root"]

                relative_directory = original_directory.relative_to(self.boundary.root)

                snapshot_directory = snapshot_root / relative_directory

                if not snapshot_directory.is_dir():
                    return ExecutionResult(
                        status="rejected",
                        stderr=(
                            "Execution working directory is excluded "
                            "from the sanitized workspace."
                        ),
                        duration_seconds=time.monotonic() - started,
                        command=command,
                    )

                return await self._execute_container(
                    request,
                    validated_command,
                    container_directory,
                    snapshot_root,
                    started,
                )

        except WorkspaceError as exc:
            return ExecutionResult(
                status="rejected",
                stderr=str(exc),
                duration_seconds=time.monotonic() - started,
                command=command,
            )

    async def _execute_container(
        self,
        request: ExecutionRequest,
        validated_command: tuple[str, ...],
        container_directory: str,
        snapshot_root: Path,
        started: float,
    ) -> ExecutionResult:
        """Run Docker against a prepared sanitized snapshot."""
        command = request.command

        container_name = f"forgecode-{uuid.uuid4().hex[:16]}"

        arguments = self._build_docker_arguments(
            request,
            validated_command,
            container_directory,
            container_name,
            snapshot_root,
        )

        try:
            process = await asyncio.create_subprocess_exec(
                self.docker_executable,
                *arguments,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

        except FileNotFoundError:
            return ExecutionResult(
                status="unavailable",
                stderr="Docker CLI could not be found.",
                duration_seconds=time.monotonic() - started,
                command=command,
            )

        except OSError as exc:
            return ExecutionResult(
                status="unavailable",
                stderr=f"Could not start Docker: {exc}",
                duration_seconds=time.monotonic() - started,
                command=command,
            )

        assert process.stdout is not None
        assert process.stderr is not None

        output_budget: list[int] = [request.max_output_bytes]

        stdout_task = asyncio.create_task(
            self._read_limited(
                process.stdout,
                output_budget,
            )
        )

        stderr_task = asyncio.create_task(
            self._read_limited(
                process.stderr,
                output_budget,
            )
        )

        try:
            await asyncio.wait_for(
                process.wait(),
                timeout=request.timeout_seconds,
            )

        except TimeoutError:
            await self._cleanup_container(container_name)
            await self._terminate_cli(process)

            stdout_result, stderr_result = await asyncio.gather(
                stdout_task,
                stderr_task,
            )

            return ExecutionResult(
                status="timed_out",
                exit_code=None,
                stdout=stdout_result[0].decode("utf-8", errors="replace"),
                stderr=stderr_result[0].decode("utf-8", errors="replace"),
                duration_seconds=time.monotonic() - started,
                output_truncated=(stdout_result[1] or stderr_result[1]),
                command=command,
            )

        except asyncio.CancelledError:
            await self._cleanup_container(container_name)
            await self._terminate_cli(process)

            await asyncio.gather(
                stdout_task,
                stderr_task,
                return_exceptions=True,
            )

            raise

        stdout_result, stderr_result = await asyncio.gather(
            stdout_task,
            stderr_task,
        )

        stderr_text = stderr_result[0].decode(
            "utf-8",
            errors="replace",
        )

        stdout_text = stdout_result[0].decode(
            "utf-8",
            errors="replace",
        )

        exit_code = process.returncode

        if exit_code is None:
            status = "failed"
        elif exit_code == 0:
            status = "succeeded"
        elif (
            "Cannot connect to the Docker daemon" in stderr_text
            or "No such image" in stderr_text
            or "pull access denied" in stderr_text
        ):
            status = "unavailable"
        else:
            status = "failed"

        return ExecutionResult(
            status=status,
            exit_code=exit_code,
            stdout=stdout_text,
            stderr=stderr_text,
            duration_seconds=time.monotonic() - started,
            output_truncated=(stdout_result[1] or stderr_result[1]),
            command=command,
        )
