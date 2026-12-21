from pathlib import Path

import pytest

from forgecode.core.exceptions import WorkspaceAccessError
from forgecode.repository.source_reader import RepositorySourceReader


def test_reader_retrieves_selected_source_files(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    reader = RepositorySourceReader(tmp_path)
    result = reader.read_files(["main.py"])

    assert result["files"] == {"main.py": "print('hello')"}
    assert result["total_characters"] == 14
    assert result["omitted_paths"] == []


def test_reader_enforces_maximum_file_count(tmp_path: Path) -> None:
    for name in ["one.py", "two.py"]:
        (tmp_path / name).write_text("pass", encoding="utf-8")

    reader = RepositorySourceReader(tmp_path, max_files=1)
    result = reader.read_files(["one.py", "two.py"])

    assert len(result["files"]) == 1
    assert result["omitted_paths"] == ["two.py"]


def test_reader_enforces_total_character_limit(tmp_path: Path) -> None:
    (tmp_path / "one.py").write_text("1234", encoding="utf-8")
    (tmp_path / "two.py").write_text("5678", encoding="utf-8")

    reader = RepositorySourceReader(
        tmp_path,
        max_total_characters=4,
    )

    result = reader.read_files(["one.py", "two.py"])

    assert result["files"] == {"one.py": "1234"}
    assert result["total_characters"] == 4
    assert result["omitted_paths"] == ["two.py"]


def test_reader_deduplicates_requested_paths(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("pass", encoding="utf-8")

    reader = RepositorySourceReader(tmp_path)
    result = reader.read_files(["main.py", "main.py"])

    assert len(result["files"]) == 1
    assert result["total_characters"] == 4


def test_reader_rejects_sensitive_environment_files(
    tmp_path: Path,
) -> None:
    (tmp_path / ".env").write_text(
        "SECRET=value",
        encoding="utf-8",
    )

    reader = RepositorySourceReader(tmp_path)

    with pytest.raises(WorkspaceAccessError):
        reader.read_files([".env"])


def test_reader_rejects_path_traversal(tmp_path: Path) -> None:
    reader = RepositorySourceReader(tmp_path)

    with pytest.raises(WorkspaceAccessError):
        reader.read_files(["../outside.py"])


def test_reader_rejects_invalid_limits(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        RepositorySourceReader(tmp_path, max_files=0)

    with pytest.raises(ValueError):
        RepositorySourceReader(tmp_path, max_file_bytes=0)

    with pytest.raises(ValueError):
        RepositorySourceReader(
            tmp_path,
            max_total_characters=0,
        )
