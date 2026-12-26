from forgecode.testing.failure_analyzer import FailureAnalyzer
from forgecode.testing.result_parser import (
    ParsedTestResult,
    TestFailure,
    TestResultParser,
)


def test_parser_extracts_the_detailed_pytest_failure_block() -> None:
    output = "\n".join(
        [
            "=================================== FAILURES "
            "==================================",
            "______________________________ test_calculate "
            "______________________________",
            "Traceback (most recent call last):",
            '  File "/workspace/myapp/service.py", line 4, in calculate_total',
            "    raise RuntimeError('broken')",
            "RuntimeError: broken",
            "=========================== short test summary info "
            "============================",
            "FAILED tests/test_service.py::test_calculate - RuntimeError: broken",
            "1 failed in 0.10s",
        ]
    )

    result = TestResultParser().parse(output)

    assert len(result.failures) == 1
    assert result.failures[0].traceback is not None
    assert 'File "/workspace/myapp/service.py"' in result.failures[0].traceback


def test_analyzer_extracts_only_paths_under_workspace_mount() -> None:
    result = ParsedTestResult(
        status="failed",
        failed=1,
        failures=[
            TestFailure(
                node_id="tests/test_service.py::test_calculate",
                message="RuntimeError: broken",
                exception_type="RuntimeError",
                traceback="\n".join(
                    [
                        '  File "/workspace/myapp/service.py", line 4, in calculate',
                        '  File "/etc/passwd", line 1, in read',
                        '  File "/workspace/../outside.py", line 2, in run',
                    ]
                ),
            )
        ],
    )

    analysis = FailureAnalyzer().analyze(result)

    assert analysis.findings[0].source_paths == ["myapp/service.py"]


def test_analyzer_deduplicates_workspace_source_paths() -> None:
    traceback = "\n".join(
        [
            '  File "/workspace/myapp/service.py", line 4, in calculate',
            '  File "/workspace/myapp/service.py", line 8, in helper',
        ]
    )
    result = ParsedTestResult(
        status="failed",
        failed=1,
        failures=[
            TestFailure(
                node_id="tests/test_service.py::test_calculate",
                message="broken",
                traceback=traceback,
            )
        ],
    )

    analysis = FailureAnalyzer().analyze(result)

    assert analysis.findings[0].source_paths == ["myapp/service.py"]


def test_parser_matches_failure_heading_without_substring_collisions() -> None:
    output = "\n".join(
        [
            "=================================== FAILURES "
            "==================================",
            "_______________________________ test_user "
            "_______________________________",
            "Traceback (most recent call last):",
            '  File "/workspace/app/user.py", line 10, in test_user',
            "AssertionError: user failure",
            "___________________________ test_user_profile "
            "___________________________",
            "Traceback (most recent call last):",
            '  File "/workspace/app/profile.py", line 20, in test_user_profile',
            "AssertionError: profile failure",
            "=========================== short test summary info "
            "============================",
            "FAILED tests/test_users.py::test_user - AssertionError: user failure",
            "FAILED tests/test_users.py::test_user_profile - "
            "AssertionError: profile failure",
            "2 failed in 0.10s",
        ]
    )

    result = TestResultParser().parse(output)

    assert len(result.failures) == 2
    assert result.failures[0].traceback is not None
    assert 'File "/workspace/app/user.py"' in result.failures[0].traceback
    assert 'File "/workspace/app/profile.py"' not in result.failures[0].traceback
    assert result.failures[1].traceback is not None
    assert 'File "/workspace/app/profile.py"' in result.failures[1].traceback
