import pytest

from forgecode.core.exceptions import WorkspaceError
from forgecode.runtime.workspace_snapshot import (
    WorkspaceSnapshotBuilder,
)


def test_snapshot_excludes_sensitive_files(tmp_path):
    (tmp_path / "main.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    (tmp_path / ".env").write_text(
        "SECRET=private",
        encoding="utf-8",
    )

    private_directory = tmp_path / ".git"
    private_directory.mkdir()

    (private_directory / "config").write_text(
        "private repository data",
        encoding="utf-8",
    )

    builder = WorkspaceSnapshotBuilder(tmp_path)

    with builder.create() as snapshot:
        assert (snapshot["root"] / "main.py").exists()
        assert not (snapshot["root"] / ".env").exists()
        assert not (snapshot["root"] / ".git").exists()

        assert "main.py" in snapshot["included_files"]


def test_snapshot_preserves_nested_source_files(tmp_path):
    source_directory = tmp_path / "src"
    source_directory.mkdir()

    source = source_directory / "main.py"
    source.write_bytes(b"print('ForgeCode')\n")

    builder = WorkspaceSnapshotBuilder(tmp_path)

    with builder.create() as snapshot:
        copied_source = snapshot["root"] / "src" / "main.py"

        assert copied_source.exists()
        assert copied_source.read_bytes() == source.read_bytes()

        assert "src/main.py" in snapshot["included_files"]


def test_snapshot_enforces_file_limit(tmp_path):
    for name in ("a.py", "b.py", "c.py"):
        (tmp_path / name).write_text(
            "print('test')",
            encoding="utf-8",
        )

    builder = WorkspaceSnapshotBuilder(
        tmp_path,
        max_files=2,
    )

    with builder.create() as snapshot:
        assert len(snapshot["included_files"]) == 2
        assert len(snapshot["omitted_files"]) == 1


def test_snapshot_enforces_total_byte_limit(tmp_path):
    (tmp_path / "a.py").write_text(
        "A" * 100,
        encoding="utf-8",
    )

    (tmp_path / "b.py").write_text(
        "B" * 100,
        encoding="utf-8",
    )

    builder = WorkspaceSnapshotBuilder(
        tmp_path,
        max_total_bytes=150,
    )

    with builder.create() as snapshot:
        assert snapshot["total_bytes"] <= 150
        assert len(snapshot["included_files"]) == 1
        assert len(snapshot["omitted_files"]) == 1


def test_snapshot_omits_binary_files(tmp_path):
    (tmp_path / "main.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    (tmp_path / "binary.dat").write_bytes(b"\x00\x01\x02\xff")

    builder = WorkspaceSnapshotBuilder(tmp_path)

    with builder.create() as snapshot:
        assert "main.py" in snapshot["included_files"]
        assert "binary.dat" in snapshot["omitted_files"]


def test_snapshot_rejects_excessive_workspace_entries(tmp_path):
    for name in ("a.py", "b.py", "c.py"):
        (tmp_path / name).write_text(
            "print('test')",
            encoding="utf-8",
        )

    builder = WorkspaceSnapshotBuilder(
        tmp_path,
        max_entries=1,
    )

    with pytest.raises(WorkspaceError), builder.create():
        pass


def test_snapshot_is_removed_after_context_exits(tmp_path):
    (tmp_path / "main.py").write_text(
        "print('hello')",
        encoding="utf-8",
    )

    builder = WorkspaceSnapshotBuilder(tmp_path)

    snapshot_path = None

    with builder.create() as snapshot:
        snapshot_path = snapshot["root"]
        assert snapshot_path.exists()

    assert snapshot_path is not None
    assert not snapshot_path.exists()


@pytest.mark.parametrize(
    "configuration",
    [
        {"max_files": 0},
        {"max_file_bytes": 0},
        {"max_total_bytes": 0},
        {"max_entries": 0},
    ],
)
def test_rejects_invalid_snapshot_limits(tmp_path, configuration):
    with pytest.raises(ValueError):
        WorkspaceSnapshotBuilder(
            tmp_path,
            **configuration,
        )
