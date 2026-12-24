import pytest

from forgecode.testing.result_parser import TestResultParser


@pytest.fixture
def parser():
    return TestResultParser()


def test_parses_successful_summary(parser):
    result = parser.parse("5 passed in 1.23s")

    assert result.status == "succeeded"
    assert result.total == 5
    assert result.passed == 5
    assert result.duration_seconds == 1.23


def test_parses_failed_summary(parser):
    result = parser.parse("2 failed in 0.27s")

    assert result.status == "failed"
    assert result.total == 2
    assert result.failed == 2


def test_parses_mixed_summary(parser):
    result = parser.parse(
        "3 passed, 2 failed, 1 skipped in 2.50s"
    )

    assert result.total == 6
    assert result.passed == 3
    assert result.failed == 2
    assert result.skipped == 1
    assert result.status == "failed"


def test_extracts_individual_failures(parser):
    output = (
        "FAILED tests/test_math.py::test_add - assert 4 == 5\n"
        "FAILED tests/test_math.py::test_divide - ZeroDivisionError\n"
        "2 failed in 0.27s"
    )

    result = parser.parse(output)

    assert len(result.failures) == 2
    assert result.failures[0].node_id == (
        "tests/test_math.py::test_add"
    )
    assert result.failures[1].node_id == (
        "tests/test_math.py::test_divide"
    )


def test_extracts_exception_type(parser):
    output = (
        "FAILED tests/test_math.py::test_divide "
        "- ZeroDivisionError: division by zero\n"
        "1 failed in 0.10s"
    )

    result = parser.parse(output)

    assert result.failures[0].exception_type == "ZeroDivisionError"


def test_extracts_collection_errors(parser):
    output = (
        "ERROR tests/test_import.py - ModuleNotFoundError: "
        "No module named 'missing_package'\n"
        "1 error in 0.10s"
    )

    result = parser.parse(output)

    assert result.status == "collection_error"
    assert len(result.collection_errors) == 1


def test_parses_skipped_tests(parser):
    result = parser.parse("4 passed, 2 skipped in 1.20s")

    assert result.status == "succeeded"
    assert result.passed == 4
    assert result.skipped == 2
    assert result.total == 6


def test_preserves_raw_output(parser):
    output = "5 passed in 1.23s"

    result = parser.parse(output)

    assert result.raw_output == output


def test_unknown_output_is_not_success(parser):
    result = parser.parse("Some unexpected execution output")

    assert result.status == "unknown"
    assert result.total == 0


def test_parses_output_from_stdout_and_stderr(parser):
    result = parser.parse(
        stdout="2 passed in 0.20s",
        stderr="Diagnostic information",
    )

    assert result.status == "succeeded"
    assert "Diagnostic information" in result.raw_output


def test_parses_xfailed_and_xpassed_counts(parser):
    result = parser.parse(
        "3 passed, 1 xfailed, 1 xpassed in 1.00s"
    )

    assert result.total == 3
    assert result.passed == 3
