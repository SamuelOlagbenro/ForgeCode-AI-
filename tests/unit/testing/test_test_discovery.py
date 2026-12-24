from pathlib import Path

import pytest

from forgecode.testing.discovery import TestDiscovery


def create_files(root: Path, paths: list[str]) -> None:
    for path in paths:
        file_path = root / path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text("# test fixture\n", encoding="utf-8")


def test_discovers_conventional_test_filenames(tmp_path):
    create_files(
        tmp_path,
        [
            "tests/test_agent.py",
            "tests/agent_test.py",
            "forgecode/agent.py",
            "main.py",
        ],
    )

    result = TestDiscovery(tmp_path).discover()

    assert result.framework == "pytest"
    assert result.test_files == [
        "tests/agent_test.py",
        "tests/test_agent.py",
    ]
    assert result.total_discovered == 2
    assert result.truncated is False


def test_ignores_non_test_python_files(tmp_path):
    create_files(
        tmp_path,
        [
            "main.py",
            "agent.py",
            "tests/helpers.py",
        ],
    )

    result = TestDiscovery(tmp_path).discover()

    assert result.framework == "none"
    assert result.test_files == []
    assert result.total_discovered == 0


def test_ignores_excluded_directories(tmp_path):
    create_files(
        tmp_path,
        [
            "tests/test_valid.py",
            ".venv/lib/test_hidden.py",
            ".git/test_hidden.py",
            "__pycache__/test_hidden.py",
        ],
    )

    result = TestDiscovery(tmp_path).discover()

    assert result.test_files == ["tests/test_valid.py"]


def test_returns_deterministically_sorted_results(tmp_path):
    create_files(
        tmp_path,
        [
            "tests/test_zebra.py",
            "tests/test_alpha.py",
            "tests/test_middle.py",
        ],
    )

    result = TestDiscovery(tmp_path).discover()

    assert result.test_files == [
        "tests/test_alpha.py",
        "tests/test_middle.py",
        "tests/test_zebra.py",
    ]


def test_enforces_maximum_test_file_limit(tmp_path):
    create_files(
        tmp_path,
        [
            "tests/test_a.py",
            "tests/test_b.py",
            "tests/test_c.py",
        ],
    )

    result = TestDiscovery(
        tmp_path,
        max_test_files=2,
    ).discover()

    assert len(result.test_files) == 2
    assert result.total_discovered == 2
    assert result.truncated is True
    assert any("file limit" in warning for warning in result.warnings)


def test_rejects_invalid_limits(tmp_path):
    with pytest.raises(ValueError):
        TestDiscovery(tmp_path, max_test_files=0)

    with pytest.raises(ValueError):
        TestDiscovery(tmp_path, max_entries=0)


def test_handles_empty_repository(tmp_path):
    result = TestDiscovery(tmp_path).discover()

    assert result.framework == "none"
    assert result.test_files == []
    assert result.total_discovered == 0
    assert result.truncated is False
