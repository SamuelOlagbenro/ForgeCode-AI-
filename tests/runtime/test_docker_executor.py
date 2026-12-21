import asyncio
from pathlib import Path
from typing import Any

import pytest

from forgecode.runtime.docker_executor import DockerExecutor
from forgecode.runtime.execution_schemas import ExecutionRequest


class FakeProcess:
    """Simulate the asynchronous process interface used by DockerExecutor."""

    def __init__(
        self,
        *,
        stdout: bytes = b"",
        stderr: bytes = b"",
        returncode: int = 0,
    ) -> None:
        self.stdout = asyncio.StreamReader()
        self.stderr = asyncio.StreamReader()

        self.stdout.feed_data(stdout)
        self.stdout.feed_eof()

        self.stderr.feed_data(stderr)
        self.stderr.feed_eof()

        self.returncode: int | None = returncode

    async def wait(self) -> int:
        assert self.returncode is not None
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9


def test_rejects_unsafe_command_without_starting_docker(tmp_path, monkeypatch):
    async def run_test():
        async def unexpected_call(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("Docker must not be invoked for rejected commands.")

        monkeypatch.setattr(
            "forgecode.runtime.docker_executor.asyncio.create_subprocess_exec",
            unexpected_call,
        )

        executor = DockerExecutor(tmp_path)

        result = await executor.execute(
            ExecutionRequest(command=["bash", "-c", "whoami"])
        )

        assert result.status == "rejected"
        assert result.exit_code is None

    asyncio.run(run_test())


def test_rejects_working_directory_outside_workspace(tmp_path):
    async def run_test():
        executor = DockerExecutor(tmp_path)

        result = await executor.execute(
            ExecutionRequest(
                command=["python", "main.py"],
                working_directory="../outside",
            )
        )

        assert result.status == "rejected"
        assert (
            "outside" in result.stderr.lower() or "traversal" in result.stderr.lower()
        )

    asyncio.run(run_test())


def test_docker_arguments_enforce_security_restrictions(tmp_path):
    executor = DockerExecutor(tmp_path)

    request = ExecutionRequest(
        command=["python", "main.py"],
    )

    arguments = executor._build_docker_arguments(
        request,
        ("python", "main.py"),
        "/workspace",
        "forgecode-test-container",
    )

    assert "--network=none" in arguments
    assert "--read-only" in arguments
    assert "--cap-drop=ALL" in arguments
    assert "--security-opt=no-new-privileges:true" in arguments
    assert "--user=65532:65532" in arguments
    assert "--pids-limit=128" in arguments
    assert "--memory=512m" in arguments
    assert "--memory-swap=512m" in arguments
    assert "--cpus=1" in arguments
    assert "--pull=never" in arguments

    workspace_mount = next(
        argument
        for argument in arguments
        if argument.startswith("--mount=type=bind,source=")
    )
    assert workspace_mount.endswith(",target=/workspace,readonly")

    assert any(
        argument.startswith("--mount=type=bind,source=") for argument in arguments
    )

    assert arguments[-2:] == ["python", "main.py"]


def test_execute_returns_successful_result(tmp_path, monkeypatch):
    async def run_test():
        calls: list[tuple[Any, ...]] = []

        async def fake_create_subprocess_exec(
            *args: Any,
            **kwargs: Any,
        ) -> FakeProcess:
            calls.append(args)

            return FakeProcess(
                stdout=b"Tests passed\n",
                stderr=b"",
                returncode=0,
            )

        monkeypatch.setattr(
            "forgecode.runtime.docker_executor.asyncio.create_subprocess_exec",
            fake_create_subprocess_exec,
        )

        executor = DockerExecutor(tmp_path)

        result = await executor.execute(
            ExecutionRequest(command=["python", "-m", "pytest", "-q"])
        )

        assert result.status == "succeeded"
        assert result.exit_code == 0
        assert result.stdout == "Tests passed\n"
        assert result.stderr == ""
        assert len(calls) == 1

        assert calls[0][0] == "docker"
        assert "run" in calls[0]

    asyncio.run(run_test())


def test_execute_reports_failed_command(tmp_path, monkeypatch):
    async def run_test():
        async def fake_create_subprocess_exec(
            *args: Any,
            **kwargs: Any,
        ) -> FakeProcess:
            return FakeProcess(
                stdout=b"",
                stderr=b"Test suite failed\n",
                returncode=1,
            )

        monkeypatch.setattr(
            "forgecode.runtime.docker_executor.asyncio.create_subprocess_exec",
            fake_create_subprocess_exec,
        )

        executor = DockerExecutor(tmp_path)

        result = await executor.execute(ExecutionRequest(command=["pytest", "-q"]))

        assert result.status == "failed"
        assert result.exit_code == 1
        assert "Test suite failed" in result.stderr

    asyncio.run(run_test())


def test_output_is_bounded_and_truncation_is_reported(tmp_path, monkeypatch):
    async def run_test():
        async def fake_create_subprocess_exec(
            *args: Any,
            **kwargs: Any,
        ) -> FakeProcess:
            return FakeProcess(
                stdout=b"A" * 800,
                stderr=b"B" * 800,
                returncode=0,
            )

        monkeypatch.setattr(
            "forgecode.runtime.docker_executor.asyncio.create_subprocess_exec",
            fake_create_subprocess_exec,
        )

        executor = DockerExecutor(tmp_path)

        result = await executor.execute(
            ExecutionRequest(
                command=["pytest", "-q"],
                max_output_bytes=1024,
            )
        )

        captured_bytes = len(result.stdout.encode("utf-8")) + len(
            result.stderr.encode("utf-8")
        )

        assert captured_bytes <= 1024
        assert result.output_truncated is True

    asyncio.run(run_test())


class HangingProcess(FakeProcess):
    """Simulate a Docker process that does not finish naturally."""

    def __init__(self) -> None:
        super().__init__()
        self.returncode = None
        self.wait_started = asyncio.Event()
        self.finished = asyncio.Event()

    async def wait(self) -> int:
        self.wait_started.set()
        await self.finished.wait()
        assert self.returncode is not None
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15
        self.finished.set()

    def kill(self) -> None:
        self.returncode = -9
        self.finished.set()


def test_execute_timeout_cleans_up_container(tmp_path, monkeypatch):
    async def run_test():
        calls: list[tuple[Any, ...]] = []
        hanging_process = HangingProcess()

        async def fake_create_subprocess_exec(
            *args: Any,
            **kwargs: Any,
        ) -> FakeProcess:
            calls.append(args)

            if len(args) > 1 and args[1] == "run":
                return hanging_process

            return FakeProcess()

        monkeypatch.setattr(
            "forgecode.runtime.docker_executor.asyncio.create_subprocess_exec",
            fake_create_subprocess_exec,
        )

        executor = DockerExecutor(tmp_path)

        result = await executor.execute(
            ExecutionRequest(
                command=["pytest", "-q"],
                timeout_seconds=1,
            )
        )

        assert result.status == "timed_out"
        assert result.exit_code is None

        docker_commands = [call[1] for call in calls if len(call) > 1]

        assert "kill" in docker_commands
        assert "rm" in docker_commands
        assert hanging_process.returncode == -15

    asyncio.run(run_test())


def test_returns_unavailable_when_docker_cli_is_missing(
    tmp_path,
    monkeypatch,
):
    async def run_test():
        async def missing_docker(
            *args: Any,
            **kwargs: Any,
        ) -> Any:
            raise FileNotFoundError("Docker CLI not found.")

        monkeypatch.setattr(
            "forgecode.runtime.docker_executor.asyncio.create_subprocess_exec",
            missing_docker,
        )

        executor = DockerExecutor(tmp_path)

        result = await executor.execute(ExecutionRequest(command=["pytest", "-q"]))

        assert result.status == "unavailable"
        assert "Docker CLI" in result.stderr

    asyncio.run(run_test())


def test_nested_working_directory_is_mapped_correctly(tmp_path):
    nested = tmp_path / "tests"
    nested.mkdir()

    executor = DockerExecutor(tmp_path)

    _, container_directory = executor._resolve_working_directory("tests")

    assert container_directory == "/workspace/tests"


def test_execute_uses_sanitized_snapshot(tmp_path, monkeypatch):
    async def run_test():
        (tmp_path / "main.py").write_text(
            "print('ForgeCode')",
            encoding="utf-8",
        )

        (tmp_path / ".env").write_text(
            "SECRET=private",
            encoding="utf-8",
        )

        git_directory = tmp_path / ".git"
        git_directory.mkdir()

        (git_directory / "config").write_text(
            "private repository data",
            encoding="utf-8",
        )

        captured_snapshots: list[Path] = []

        async def fake_create_subprocess_exec(
            *args: Any,
            **kwargs: Any,
        ) -> FakeProcess:
            arguments = list(args)

            mount = next(
                argument
                for argument in arguments
                if argument.startswith("--mount=type=bind,source=")
            )

            source = mount.split("source=", 1)[1].split(",target=", 1)[0]

            snapshot_root = Path(source)
            captured_snapshots.append(snapshot_root)

            assert snapshot_root.resolve() != tmp_path.resolve()
            assert snapshot_root.exists()
            assert (snapshot_root / "main.py").exists()
            assert not (snapshot_root / ".env").exists()
            assert not (snapshot_root / ".git").exists()

            assert "--read-only" in arguments
            assert mount.endswith(",target=/workspace,readonly")

            return FakeProcess(
                stdout=b"ForgeCode execution successful\n",
                returncode=0,
            )

        monkeypatch.setattr(
            "forgecode.runtime.docker_executor.asyncio.create_subprocess_exec",
            fake_create_subprocess_exec,
        )

        executor = DockerExecutor(tmp_path)

        result = await executor.execute(ExecutionRequest(command=["python", "main.py"]))

        assert result.status == "succeeded"
        assert len(captured_snapshots) == 1
        assert not captured_snapshots[0].exists()

        # The original project remains unchanged.
        assert (tmp_path / ".env").exists()
        assert (tmp_path / "main.py").exists()

    asyncio.run(run_test())


def test_execute_cancellation_cleans_up_container(tmp_path, monkeypatch):
    async def run_test():
        calls: list[tuple[Any, ...]] = []
        hanging_process = HangingProcess()

        async def fake_create_subprocess_exec(
            *args: Any,
            **kwargs: Any,
        ) -> FakeProcess:
            calls.append(args)

            if len(args) > 1 and args[1] == "run":
                return hanging_process

            return FakeProcess()

        monkeypatch.setattr(
            "forgecode.runtime.docker_executor.asyncio.create_subprocess_exec",
            fake_create_subprocess_exec,
        )

        executor = DockerExecutor(tmp_path)

        task = asyncio.create_task(
            executor.execute(
                ExecutionRequest(command=["pytest", "-q"])
            )
        )

        await hanging_process.wait_started.wait()
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

        docker_commands = [
            call[1] for call in calls if len(call) > 1
        ]

        assert "kill" in docker_commands
        assert "rm" in docker_commands
        assert hanging_process.returncode == -15

    asyncio.run(run_test())
