import pytest

from forgecode.testing.failure_analyzer import FailureAnalyzer
from forgecode.testing.result_parser import (
    ParsedTestResult,
    TestFailure,
)


@pytest.fixture
def analyzer():
    return FailureAnalyzer()


@pytest.mark.parametrize(
    ("exception_type", "expected_category"),
    [
        ("AssertionError", "assertion"),
        ("ModuleNotFoundError", "import"),
        ("ImportError", "import"),
        ("SyntaxError", "syntax"),
        ("IndentationError", "syntax"),
        ("TabError", "syntax"),
        ("TypeError", "type"),
        ("AttributeError", "attribute"),
        ("NameError", "name"),
        ("UnboundLocalError", "name"),
        ("ValueError", "runtime"),
        ("KeyError", "runtime"),
        ("IndexError", "runtime"),
        ("ZeroDivisionError", "runtime"),
    ],
)
def test_classifies_known_exceptions(
    analyzer,
    exception_type,
    expected_category,
):
    result = ParsedTestResult(
        status="failed",
        failed=1,
        failures=[
            TestFailure(
                node_id="tests/test_example.py::test_failure",
                message="Example failure",
                exception_type=exception_type,
            )
        ],
    )

    analysis = analyzer.analyze(result)

    assert analysis.status == "analyzed"
    assert analysis.total_failures == 1
    assert analysis.findings[0].category == expected_category
    assert analysis.findings[0].exception_type == exception_type


def test_classifies_unknown_error_as_runtime(analyzer):
    result = ParsedTestResult(
        status="failed",
        failed=1,
        failures=[
            TestFailure(
                node_id="tests/test_example.py::test_failure",
                message="Custom failure",
                exception_type="CustomRuntimeError",
            )
        ],
    )

    analysis = analyzer.analyze(result)

    assert analysis.findings[0].category == "runtime"
    assert "CustomRuntimeError" in analysis.findings[0].likely_cause


def test_classifies_unknown_exception(analyzer):
    result = ParsedTestResult(
        status="failed",
        failed=1,
        failures=[
            TestFailure(
                node_id="tests/test_example.py::test_failure",
                message="Unexpected failure",
                exception_type="CustomFailure",
            )
        ],
    )

    analysis = analyzer.analyze(result)

    assert analysis.findings[0].category == "unknown"


def test_detects_assertion_from_message(analyzer):
    result = ParsedTestResult(
        status="failed",
        failed=1,
        failures=[
            TestFailure(
                node_id="tests/test_math.py::test_add",
                message="assert expected == actual",
            )
        ],
    )

    analysis = analyzer.analyze(result)

    assert analysis.findings[0].category == "assertion"


def test_returns_no_failures_for_successful_run(analyzer):
    result = ParsedTestResult(
        status="succeeded",
        total=5,
        passed=5,
    )

    analysis = analyzer.analyze(result)

    assert analysis.status == "no_failures"
    assert analysis.total_failures == 0
    assert analysis.findings == []


def test_returns_incomplete_for_unknown_result(analyzer):
    result = ParsedTestResult(status="unknown")

    analysis = analyzer.analyze(result)

    assert analysis.status == "incomplete"
    assert analysis.findings == []


def test_analyzes_collection_errors(analyzer):
    result = ParsedTestResult(
        status="collection_error",
        collection_errors=[
            "tests/test_example.py: ModuleNotFoundError: missing_module"
        ],
    )

    analysis = analyzer.analyze(result)

    assert analysis.status == "analyzed"
    assert analysis.total_failures == 1
    assert analysis.findings[0].category == "collection"
    assert analysis.findings[0].test_id == "tests/test_example.py"


def test_handles_missing_individual_failure_details(analyzer):
    result = ParsedTestResult(
        status="failed",
        failed=2,
        summary="2 tests failed",
        raw_output="Failure output",
    )

    analysis = analyzer.analyze(result)

    assert analysis.status == "analyzed"
    assert analysis.total_failures == 1
    assert analysis.findings[0].category == "unknown"
    assert analysis.findings[0].test_id == "unknown"
    assert analysis.findings[0].evidence == ["Failure output"]


def test_collects_failure_evidence(analyzer):
    traceback = "\n".join(
        f"traceback line {number}"
        for number in range(1, 15)
    )

    result = ParsedTestResult(
        status="failed",
        failed=1,
        failures=[
            TestFailure(
                node_id="tests/test_example.py::test_failure",
                message="assert 2 == 5",
                exception_type="AssertionError",
                traceback=traceback,
            )
        ],
    )

    analysis = analyzer.analyze(result)
    finding = analysis.findings[0]

    assert "assert 2 == 5" in finding.evidence
    assert len(finding.evidence) <= 10
    assert "traceback line 14" in finding.evidence


def test_analyzes_multiple_failures(analyzer):
    result = ParsedTestResult(
        status="failed",
        failed=2,
        failures=[
            TestFailure(
                node_id="tests/test_math.py::test_add",
                message="assert 2 == 5",
                exception_type="AssertionError",
            ),
            TestFailure(
                node_id="tests/test_imports.py::test_import",
                message="missing dependency",
                exception_type="ModuleNotFoundError",
            ),
        ],
    )

    analysis = analyzer.analyze(result)

    assert analysis.status == "analyzed"
    assert analysis.total_failures == 2
    assert {
        finding.category for finding in analysis.findings
    } == {"assertion", "import"}


def test_generates_recommended_investigation(analyzer):
    result = ParsedTestResult(
        status="failed",
        failed=1,
        failures=[
            TestFailure(
                node_id="tests/test_example.py::test_failure",
                message="Missing attribute",
                exception_type="AttributeError",
            )
        ],
    )

    analysis = analyzer.analyze(result)

    assert analysis.findings[0].recommended_investigation
    assert analysis.findings[0].likely_cause
