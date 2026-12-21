from pathlib import Path

import pytest

from forgecode.repository.indexer import RepositoryIndexer


def test_indexer_discovers_files(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("print('hello')", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Project", encoding="utf-8")

    files = RepositoryIndexer(tmp_path).index()

    paths = [item.path for item in files]

    assert paths == ["README.md", "main.py"]


def test_indexer_ignores_generated_directories(tmp_path: Path) -> None:
    ignored = tmp_path / ".venv"
    ignored.mkdir()
    (ignored / "secret.py").write_text("ignored", encoding="utf-8")

    (tmp_path / "main.py").write_text("safe", encoding="utf-8")

    files = RepositoryIndexer(tmp_path).index()

    assert [item.path for item in files] == ["main.py"]


def test_indexer_ignores_environment_files(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("SECRET=value", encoding="utf-8")
    (tmp_path / ".env.local").write_text("SECRET=value", encoding="utf-8")
    (tmp_path / "main.py").write_text("safe", encoding="utf-8")

    files = RepositoryIndexer(tmp_path).index()

    assert [item.path for item in files] == ["main.py"]


def test_indexer_records_file_metadata(tmp_path: Path) -> None:
    content = "hello world"
    (tmp_path / "example.py").write_text(content, encoding="utf-8")

    files = RepositoryIndexer(tmp_path).index()

    assert len(files) == 1
    assert files[0].path == "example.py"
    assert files[0].extension == ".py"
    assert files[0].size_bytes == len(content.encode("utf-8"))


def test_indexer_rejects_non_directory(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("content", encoding="utf-8")

    with pytest.raises(ValueError):
        RepositoryIndexer(file_path)


def test_indexer_to_dict_returns_metadata(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("pass", encoding="utf-8")

    result = RepositoryIndexer(tmp_path).to_dict()

    assert result == [
        {
            "path": "main.py",
            "extension": ".py",
            "size_bytes": 4,
        }
    ]
