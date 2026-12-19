import pytest

from forgecode.core.exceptions import (
    WorkspaceAccessError,
    WorkspaceError,
)
from forgecode.tools.filesystem import FileSystemTools


def test_lists_workspace_files(tmp_path):
    (tmp_path / "main.py").write_text(
        "print('ForgeCode')",
        encoding="utf-8",
    )

    tools = FileSystemTools(tmp_path)

    result = tools.list_directory()

    assert result["truncated"] is False
    assert any(
        entry["path"] == "main.py"
        for entry in result["entries"]
    )


def test_recursively_lists_project_files(tmp_path):
    source = tmp_path / "src"
    source.mkdir()

    (source / "main.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    tools = FileSystemTools(tmp_path)

    result = tools.list_directory(recursive=True)

    paths = [entry["path"] for entry in result["entries"]]

    assert "src" in paths
    assert "src/main.py" in paths


def test_excludes_sensitive_files_and_directories(tmp_path):
    (tmp_path / ".env").write_text(
        "SECRET=value",
        encoding="utf-8",
    )

    (tmp_path / "credentials.json").write_text(
        "{}",
        encoding="utf-8",
    )

    git_dir = tmp_path / ".git"
    git_dir.mkdir()

    (git_dir / "config").write_text(
        "private",
        encoding="utf-8",
    )

    venv_dir = tmp_path / ".venv"
    venv_dir.mkdir()

    tools = FileSystemTools(tmp_path)

    result = tools.list_directory(recursive=True)

    paths = [entry["path"] for entry in result["entries"]]

    assert ".env" not in paths
    assert "credentials.json" not in paths
    assert ".git" not in paths
    assert ".venv" not in paths
    assert ".git/config" not in paths


@pytest.mark.parametrize(
    "filename",
    [
        ".env",
        ".env.local",
        ".env.production",
        "credentials.json",
        "secrets.yaml",
        "id_rsa",
        "private.pem",
        "server.key",
    ],
)
def test_rejects_direct_read_of_sensitive_files(tmp_path, filename):
    secret = tmp_path / filename
    secret.write_text("sensitive", encoding="utf-8")

    tools = FileSystemTools(tmp_path)

    with pytest.raises(WorkspaceAccessError):
        tools.read_file(filename)


def test_reads_existing_utf8_file(tmp_path):
    source = tmp_path / "main.py"
    source.write_text(
        "print('ForgeCode AI')",
        encoding="utf-8",
    )

    tools = FileSystemTools(tmp_path)

    assert tools.read_file("main.py") == "print('ForgeCode AI')"


def test_rejects_path_traversal(tmp_path):
    tools = FileSystemTools(tmp_path)

    with pytest.raises(WorkspaceAccessError):
        tools.read_file("../outside.txt")


def test_rejects_missing_file(tmp_path):
    tools = FileSystemTools(tmp_path)

    with pytest.raises(WorkspaceError):
        tools.read_file("missing.py")


def test_rejects_directory_as_file(tmp_path):
    source = tmp_path / "src"
    source.mkdir()

    tools = FileSystemTools(tmp_path)

    with pytest.raises(WorkspaceError):
        tools.read_file("src")


def test_rejects_oversized_file(tmp_path):
    source = tmp_path / "large.txt"
    source.write_text("A" * 20, encoding="utf-8")

    tools = FileSystemTools(
        tmp_path,
        max_read_bytes=10,
    )

    with pytest.raises(WorkspaceError):
        tools.read_file("large.txt")


def test_rejects_binary_file(tmp_path):
    source = tmp_path / "image.bin"
    source.write_bytes(b"\x00\x01\x02\x03")

    tools = FileSystemTools(tmp_path)

    with pytest.raises(WorkspaceError):
        tools.read_file("image.bin")


def test_reports_truncated_directory_listing(tmp_path):
    for filename in ["a.py", "b.py", "c.py"]:
        (tmp_path / filename).write_text(
            "pass",
            encoding="utf-8",
        )

    tools = FileSystemTools(
        tmp_path,
        max_entries=2,
    )

    result = tools.list_directory()

    assert len(result["entries"]) == 2
    assert result["truncated"] is True