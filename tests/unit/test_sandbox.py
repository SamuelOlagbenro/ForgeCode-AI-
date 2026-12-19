import pytest

from forgecode.core.exceptions import (
    WorkspaceAccessError,
    WorkspaceError,
)
from forgecode.runtime.sandbox import WorkspaceBoundary


def test_resolves_valid_relative_path(tmp_path):
    boundary = WorkspaceBoundary(tmp_path)

    result = boundary.resolve_path("src/main.py")

    assert result == (tmp_path / "src" / "main.py").resolve()


def test_allows_workspace_root_when_requested(tmp_path):
    boundary = WorkspaceBoundary(tmp_path)

    result = boundary.resolve_path(
        ".",
        allow_root=True,
    )

    assert result == tmp_path.resolve()


def test_rejects_workspace_root_by_default(tmp_path):
    boundary = WorkspaceBoundary(tmp_path)

    with pytest.raises(WorkspaceError):
        boundary.resolve_path(".")


@pytest.mark.parametrize(
    "path",
    [
        "../outside.txt",
        "../../outside.txt",
        r"..\outside.txt",
        "src/../../outside.txt",
    ],
)
def test_rejects_path_traversal(tmp_path, path):
    boundary = WorkspaceBoundary(tmp_path)

    with pytest.raises(WorkspaceAccessError):
        boundary.resolve_path(path)


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "C:\\Windows\\System32",
        "D:/private/data.txt",
        r"\\server\share\secret.txt",
    ],
)
def test_rejects_absolute_paths(tmp_path, path):
    boundary = WorkspaceBoundary(tmp_path)

    with pytest.raises(WorkspaceAccessError):
        boundary.resolve_path(path)


def test_rejects_empty_path(tmp_path):
    boundary = WorkspaceBoundary(tmp_path)

    with pytest.raises(WorkspaceError):
        boundary.resolve_path("")


def test_rejects_null_byte(tmp_path):
    boundary = WorkspaceBoundary(tmp_path)

    with pytest.raises(WorkspaceError):
        boundary.resolve_path("src/main.py\x00")


def test_rejects_missing_required_path(tmp_path):
    boundary = WorkspaceBoundary(tmp_path)

    with pytest.raises(WorkspaceError):
        boundary.resolve_path(
            "src/missing.py",
            must_exist=True,
        )


def test_accepts_existing_file(tmp_path):
    source = tmp_path / "main.py"
    source.write_text(
        "print('ForgeCode')",
        encoding="utf-8",
    )

    boundary = WorkspaceBoundary(tmp_path)

    result = boundary.resolve_path(
        "main.py",
        must_exist=True,
    )

    assert result == source.resolve()


def test_rejects_symlink_escape(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    external_file = tmp_path / "private.txt"
    external_file.write_text(
        "private data",
        encoding="utf-8",
    )

    symlink = workspace / "external.txt"

    try:
        symlink.symlink_to(external_file)

    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable.")

    boundary = WorkspaceBoundary(workspace)

    with pytest.raises(WorkspaceAccessError):
        boundary.resolve_path("external.txt")