import hashlib
import os

import pytest

from forgecode.core.exceptions import (
    ApprovalRequiredError,
    WorkspaceAccessError,
    WorkspaceError,
)
from forgecode.tools.edit_schemas import FileEditProposal
from forgecode.tools.multi_file_editor import MultiFileEditor
from forgecode.tools.multi_file_schemas import MultiFileEditProposal


def create_proposal(root, path, new_content):
    """Create a proposal using the current file hash."""

    source = root / path

    return FileEditProposal(
        path=path,
        expected_sha256=hashlib.sha256(
            source.read_bytes()
        ).hexdigest(),
        new_content=new_content,
        reason="Update source file for testing.",
    )


def test_preview_generates_multiple_diffs(tmp_path):
    (tmp_path / "main.py").write_text("old main\n")
    (tmp_path / "auth.py").write_text("old auth\n")

    editor = MultiFileEditor(tmp_path)

    proposal = MultiFileEditProposal(
        edits=[
            create_proposal(tmp_path, "main.py", "new main\n"),
            create_proposal(tmp_path, "auth.py", "new auth\n"),
        ]
    )

    preview = editor.preview(proposal)

    assert preview.total_files == 2
    assert preview.changed_files == 2
    assert preview.unchanged_files == 0

    assert (tmp_path / "main.py").read_text() == "old main\n"
    assert (tmp_path / "auth.py").read_text() == "old auth\n"


def test_apply_requires_approval(tmp_path):
    (tmp_path / "main.py").write_bytes(b"original\n")

    editor = MultiFileEditor(tmp_path)

    proposal = MultiFileEditProposal(
        edits=[
            create_proposal(tmp_path, "main.py", "updated\n")
        ]
    )

    with pytest.raises(ApprovalRequiredError):
        editor.apply(proposal)

    assert (tmp_path / "main.py").read_text() == "original\n"


def test_apply_updates_multiple_files(tmp_path):
    (tmp_path / "main.py").write_text("old main\n")
    (tmp_path / "auth.py").write_text("old auth\n")

    editor = MultiFileEditor(tmp_path)

    proposal = MultiFileEditProposal(
        edits=[
            create_proposal(tmp_path, "main.py", "new main\n"),
            create_proposal(tmp_path, "auth.py", "new auth\n"),
        ]
    )

    result = editor.apply(proposal, approved=True)

    assert result.status == "applied"
    assert result.total_files == 2
    assert result.changed_files == 2

    assert (tmp_path / "main.py").read_text() == "new main\n"
    assert (tmp_path / "auth.py").read_text() == "new auth\n"


def test_apply_rejects_stale_file_before_modification(tmp_path):
    (tmp_path / "main.py").write_bytes(b"original\n")
    (tmp_path / "auth.py").write_text("original auth\n")

    editor = MultiFileEditor(tmp_path)

    proposal = MultiFileEditProposal(
        edits=[
            create_proposal(tmp_path, "main.py", "updated\n"),
            create_proposal(tmp_path, "auth.py", "updated auth\n"),
        ]
    )

    (tmp_path / "auth.py").write_text("external modification\n")

    with pytest.raises(WorkspaceError, match="changed"):
        editor.apply(proposal, approved=True)

    assert (tmp_path / "main.py").read_text() == "original\n"
    assert (tmp_path / "auth.py").read_text() == "external modification\n"


def test_apply_rolls_back_when_replacement_fails(tmp_path, monkeypatch):
    (tmp_path / "main.py").write_text("original main\n")
    (tmp_path / "auth.py").write_text("original auth\n")

    editor = MultiFileEditor(tmp_path)

    proposal = MultiFileEditProposal(
        edits=[
            create_proposal(tmp_path, "main.py", "updated main\n"),
            create_proposal(tmp_path, "auth.py", "updated auth\n"),
        ]
    )

    real_replace = os.replace
    failed = False

    def fail_once(source, destination):
        nonlocal failed

        if str(destination).endswith("auth.py") and not failed:
            failed = True
            raise OSError("Simulated replacement failure")

        return real_replace(source, destination)

    monkeypatch.setattr(
        "forgecode.tools.multi_file_editor.os.replace",
        fail_once,
    )

    with pytest.raises(WorkspaceError, match="transaction failed"):
        editor.apply(proposal, approved=True)

    assert (tmp_path / "main.py").read_text() == "original main\n"
    assert (tmp_path / "auth.py").read_text() == "original auth\n"


def test_apply_rejects_sensitive_files(tmp_path):
    (tmp_path / ".env").write_text("SECRET=value")

    editor = MultiFileEditor(tmp_path)

    proposal = MultiFileEditProposal(
        edits=[
            FileEditProposal(
                path=".env",
                expected_sha256=hashlib.sha256(
                    b"SECRET=value"
                ).hexdigest(),
                new_content="SECRET=changed",
                reason="Test sensitive file protection.",
            )
        ]
    )

    with pytest.raises(WorkspaceAccessError):
        editor.apply(proposal, approved=True)


def test_apply_returns_no_changes_for_unchanged_files(tmp_path):
    (tmp_path / "main.py").write_bytes(b"original\n")

    editor = MultiFileEditor(tmp_path)

    proposal = MultiFileEditProposal(
        edits=[
            create_proposal(tmp_path, "main.py", "original\n")
        ]
    )

    result = editor.apply(proposal, approved=True)

    assert result.status == "no_changes"
    assert result.changed_files == 0
    assert (tmp_path / "main.py").read_text() == "original\n"