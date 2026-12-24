import asyncio
from unittest.mock import AsyncMock

import pytest

from forgecode.runtime.execution_schemas import ExecutionResult
from forgecode.testing.discovery import TestDiscoveryResult
from forgecode.testing.runner import TestRunner


def run_async(coroutine):
    return asyncio.run(coroutine)


@pytest.fixture
def executor():
    mock = AsyncMock()
    mock.execute.return_value = ExecutionResult(
        status="succeeded",
        exit_code=0,
        stdout="5 passed in 0.10s",
        command=["pytest"],
    )
    return mock


@pytest.fixture
def discovery():
    return TestDiscoveryResult(
        framework="pytest",
        test_files=["tests/test_agent.py"],
    )


def test_runs_discovered_tests(executor, discovery):
    result = run_async(TestRunner(executor).run(discovery))

    assert result.status == "succeeded"
    assert result.total_test_files == 1
    assert result.test_files == ["tests/test_agent.py"]
    executor.execute.assert_awaited_once()


def test_constructs_safe_pytest_command(executor, discovery):
    run_async(TestRunner(executor).run(discovery))

    request = executor.execute.await_args.args[0]

    assert request.command == [
        "pytest",
        "-p",
        "no:cacheprovider",
        "-q",
        "--basetemp=/tmp/forgecode-pytest",
        "tests/test_agent.py",
    ]


def test_rejects_parent_directory_traversal(executor):
    result = run_async(
        TestRunner(executor).run(
            TestDiscoveryResult(
                framework="pytest",
                test_files=["../outside/test.py"],
            )
        )
    )

    assert result.status == "rejected"
    executor.execute.assert_not_awaited()


@pytest.mark.parametrize(
    "path",
    [
        "C:/outside/test.py",
        "C:\\outside\\test.py",
        "/outside/test.py",
        "tests/../outside/test.py",
        "tests/helper.txt",
    ],
)
def test_rejects_unsafe_paths(executor, path):
    result = run_async(
        TestRunner(executor).run(
            TestDiscoveryResult(
                framework="pytest",
                test_files=[path],
            )
        )
    )

    assert result.status == "rejected"
    executor.execute.assert_not_awaited()


def test_rejects_duplicate_paths(executor):
    result = run_async(
        TestRunner(executor).run(
            TestDiscoveryResult(
                framework="pytest",
                test_files=[
                    "tests/test_agent.py",
                    "tests/test_agent.py",
                ],
            )
        )
    )

    assert result.status == "rejected"
    executor.execute.assert_not_awaited()


def test_rejects_truncated_discovery(executor):
    result = run_async(
        TestRunner(executor).run(
            TestDiscoveryResult(
                framework="pytest",
                test_files=["tests/test_agent.py"],
                truncated=True,
            )
        )
    )

    assert result.status == "rejected"
    assert result.error is not None
    assert "truncated" in result.error
    executor.execute.assert_not_awaited()


def test_handles_empty_test_suite(executor):
    result = run_async(
        TestRunner(executor).run(
            TestDiscoveryResult(
                framework="none",
                test_files=[],
            )
        )
    )

    assert result.status == "no_tests"
    executor.execute.assert_not_awaited()


def test_propagates_execution_failure(executor, discovery):
    executor.execute.return_value = ExecutionResult(
        status="failed",
        exit_code=1,
        stderr="1 failed",
        command=["pytest"],
    )

    result = run_async(TestRunner(executor).run(discovery))

    assert result.status == "failed"
    assert result.error == "1 failed"


def test_propagates_execution_timeout(executor, discovery):
    executor.execute.return_value = ExecutionResult(
        status="timed_out",
        exit_code=None,
        stderr="Execution timed out",
        command=["pytest"],
    )

    result = run_async(TestRunner(executor).run(discovery))

    assert result.status == "timed_out"


def test_propagates_resource_limits(executor, discovery):
    runner = TestRunner(
        executor,
        timeout_seconds=90,
        memory_limit_mb=768,
        cpu_limit=1.5,
        max_output_bytes=32768,
    )

    run_async(runner.run(discovery))

    request = executor.execute.await_args.args[0]

    assert request.timeout_seconds == 90
    assert request.memory_limit_mb == 768
    assert request.cpu_limit == 1.5
    assert request.max_output_bytes == 32768


def test_rejects_invalid_file_limit(executor):
    with pytest.raises(ValueError):
        TestRunner(executor, max_test_files=0)
