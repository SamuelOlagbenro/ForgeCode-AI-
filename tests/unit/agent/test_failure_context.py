from unittest.mock import MagicMock

import pytest

from forgecode.agent.failure_context import FailureContextBuilder


@pytest.fixture
def source_reader() -> MagicMock:
    reader = MagicMock()
    reader.read_files.return_value = {
        "files": {
            "tests/test_example.py": "def test_example(): pass",
            "forgecode/example.py": "def example(): return True",
        },
        "total_characters": 50,
        "omitted_paths": [],
    }
    return reader


@pytest.fixture
def builder(source_reader: MagicMock) -> FailureContextBuilder:
    return FailureContextBuilder(source_reader)


@pytest.fixture
def failure_analysis() -> dict:
    return {
        "status": "analyzed",
        "summary": "One test failed because of an assertion.",
        "findings": [
            {
                "test_id": "tests/test_example.py::test_example",
                "category": "assertion",
                "recommended_investigation": "Inspect the expected value.",
            }
        ],
    }


def test_extract_test_paths(builder: FailureContextBuilder) -> None:
    paths = builder._extract_test_paths(
        [
            "tests/test_one.py::test_one",
            "tests/test_two.py::test_two",
            "tests/test_one.py::test_three",
        ]
    )

    assert paths == ["tests/test_one.py", "tests/test_two.py"]


@pytest.mark.parametrize(
    "path",
    [
        "../outside.py",
        "..\\outside.py",
        "/absolute/path.py",
        "C:\\Users\\test.py",
        "",
        "   ",
    ],
)
def test_rejects_unsafe_paths(
    builder: FailureContextBuilder,
    path: str,
) -> None:
    assert builder._safe_relative_path(path) is None


def test_normalizes_windows_relative_paths(
    builder: FailureContextBuilder,
) -> None:
    assert (
        builder._safe_relative_path("tests\\unit\\test_example.py")
        == "tests/unit/test_example.py"
    )


def test_extract_findings(builder: FailureContextBuilder) -> None:
    analysis = {
        "findings": [
            {
                "test_id": "tests/test_a.py::test_a",
                "category": "assertion",
                "recommended_investigation": "Inspect assertion.",
            },
            {
                "test_id": "tests/test_b.py::test_b",
                "category": "runtime",
                "recommended_investigation": "Inspect runtime error.",
            },
            {
                "test_id": "tests/test_a.py::test_a",
                "category": "assertion",
                "recommended_investigation": "Inspect assertion.",
            },
        ]
    }

    test_ids, categories, investigations = builder._extract_findings(
        analysis
    )

    assert test_ids == [
        "tests/test_a.py::test_a",
        "tests/test_b.py::test_b",
    ]
    assert categories == ["assertion", "runtime"]
    assert investigations == [
        "Inspect assertion.",
        "Inspect runtime error.",
    ]


def test_rejects_non_list_findings(
    builder: FailureContextBuilder,
) -> None:
    with pytest.raises(ValueError, match="findings must be a list"):
        builder._extract_findings({"findings": "invalid"})


def test_builds_failure_context(
    builder: FailureContextBuilder,
    source_reader: MagicMock,
    failure_analysis: dict,
) -> None:
    context = builder.build(failure_analysis)

    assert context.summary == failure_analysis["summary"]
    assert context.failed_test_ids == [
        "tests/test_example.py::test_example"
    ]
    assert context.failure_categories == ["assertion"]
    assert context.recommended_investigations == [
        "Inspect the expected value."
    ]
    assert "tests/test_example.py" in context.relevant_source_files
    assert context.total_source_characters == 50

    source_reader.read_files.assert_called_once_with(
        ["tests/test_example.py"]
    )


def test_rejects_unanalyzed_failure(
    builder: FailureContextBuilder,
) -> None:
    with pytest.raises(ValueError, match="requires an analyzed"):
        builder.build({"status": "failed", "findings": []})


def test_rejects_non_dictionary_analysis(
    builder: FailureContextBuilder,
) -> None:
    with pytest.raises(ValueError, match="must be a dictionary"):
        builder.build("invalid")  # type: ignore[arg-type]


def test_rejects_unsafe_additional_source_paths(
    builder: FailureContextBuilder,
    source_reader: MagicMock,
    failure_analysis: dict,
) -> None:
    builder.build(
        failure_analysis,
        additional_source_paths=[
            "../outside.py",
            "..\\outside.py",
            "forgecode/agent/safe.py",
        ],
    )

    source_reader.read_files.assert_called_once_with(
        [
            "tests/test_example.py",
            "forgecode/agent/safe.py",
        ]
    )


def test_limits_source_files(
    source_reader: MagicMock,
    failure_analysis: dict,
) -> None:
    limited_builder = FailureContextBuilder(
        source_reader,
        max_source_files=1,
    )

    limited_builder.build(
        failure_analysis,
        additional_source_paths=[
            "forgecode/first.py",
            "forgecode/second.py",
        ],
    )

    source_reader.read_files.assert_called_once_with(
        ["tests/test_example.py"]
    )


def test_limits_previous_attempts(
    source_reader: MagicMock,
    failure_analysis: dict,
) -> None:
    limited_builder = FailureContextBuilder(
        source_reader,
        max_previous_attempts=2,
    )

    attempts = [
        {"iteration": 1},
        {"iteration": 2},
        {"iteration": 3},
        {"iteration": 4},
    ]

    context = limited_builder.build(
        failure_analysis,
        previous_attempts=attempts,
    )

    assert context.previous_attempts == [
        {"iteration": 3},
        {"iteration": 4},
    ]


def test_zero_previous_attempt_limit(
    source_reader: MagicMock,
    failure_analysis: dict,
) -> None:
    limited_builder = FailureContextBuilder(
        source_reader,
        max_previous_attempts=0,
    )

    context = limited_builder.build(
        failure_analysis,
        previous_attempts=[{"iteration": 1}],
    )

    assert context.previous_attempts == []


def test_rejects_invalid_limits(source_reader: MagicMock) -> None:
    with pytest.raises(ValueError, match="max_source_files"):
        FailureContextBuilder(source_reader, max_source_files=0)

    with pytest.raises(ValueError, match="max_previous_attempts"):
        FailureContextBuilder(source_reader, max_previous_attempts=-1)
