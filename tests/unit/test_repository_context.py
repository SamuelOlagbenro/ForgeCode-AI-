from pathlib import Path

import pytest

from forgecode.repository.context import RepositoryContextBuilder


def test_context_builder_combines_repository_metadata(
    tmp_path: Path,
) -> None:
    (tmp_path / "main.py").write_text("print('hello')", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]", encoding="utf-8")

    context = RepositoryContextBuilder(tmp_path).build()

    assert context["indexed_file_count"] == 2
    assert context["file_paths"] == ["main.py", "pyproject.toml"]

    summary = context["summary"]
    assert isinstance(summary, dict)
    assert summary["languages"] == {"Python": 1}
    assert summary["manifest_files"] == ["pyproject.toml"]


def test_context_builder_limits_file_paths(tmp_path: Path) -> None:
    for index in range(5):
        (tmp_path / f"file_{index}.py").write_text(
            "pass",
            encoding="utf-8",
        )

    context = RepositoryContextBuilder(
        tmp_path,
        max_paths=2,
    ).build()

    assert context["indexed_file_count"] == 5
    assert len(context["file_paths"]) == 2
    assert context["file_paths_truncated"] is True


def test_context_builder_marks_complete_path_list(
    tmp_path: Path,
) -> None:
    (tmp_path / "main.py").write_text("pass", encoding="utf-8")

    context = RepositoryContextBuilder(tmp_path).build()

    assert context["file_paths_truncated"] is False


def test_context_builder_rejects_invalid_path_limit(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError):
        RepositoryContextBuilder(tmp_path, max_paths=0)


def test_context_builder_handles_empty_repository(
    tmp_path: Path,
) -> None:
    context = RepositoryContextBuilder(tmp_path).build()

    assert context["indexed_file_count"] == 0
    assert context["file_paths"] == []
    assert context["file_paths_truncated"] is False
