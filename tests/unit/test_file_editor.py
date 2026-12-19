import hashlib
from pathlib import Path

import pytest

from forgecode.core.exceptions import (
    ApprovalRequiredError,
    WorkspaceAccessError,
    WorkspaceError,
)
from forgecode.tools.edit_schemas import FileEditProposal
from forgecode.tools.file_editor import FileEditor


def create_proposal(
    workspace_root: Path,
    path: str,
    new_content: str,
) -> FileEditProposal:
    """Create a proposal using the actual file's SHA-256 hash."""

    source = workspace_root / path

    expected_hash = hashlib.sha256(
        source.read_bytes()
    ).hexdigest()

    return FileEditProposal(
        path=path,
        expected_sha256=expected_hash,
        new_content=new_content,
        reason="Update file content for testing.",
    )


def test_preview_generates_diff_without_modifying_file(tmp_path):
    source = tmp_path / "main.py"
    source.write_bytes(b"print('Hello')\n")

    editor = FileEditor(tmp_path)

    proposal = create_proposal(
        tmp_path,
        "main.py",
        "print('ForgeCode')\n",
    )

    preview = editor.preview(proposal)

    assert preview["has_changes"] is True
    assert "print('ForgeCode')" in preview["diff"]

    # Preview must not modify the original file.
    assert source.read_bytes() == b"print('Hello')\n"


def test_apply_rejects_edits_without_approval(tmp_path):
    source = tmp_path / "main.py"
    source.write_bytes(b"original\n")

    editor = FileEditor(tmp_path)

    proposal = create_proposal(
        tmp_path,
        "main.py",
        "updated\n",
    )

    with pytest.raises(ApprovalRequiredError):
        editor.apply(proposal)

    assert source.read_bytes() == b"original\n"


def test_apply_writes_file_after_approval(tmp_path):
    source = tmp_path / "main.py"
    source.write_bytes(b"original\n")

    editor = FileEditor(tmp_path)

    proposal = create_proposal(
        tmp_path,
        "main.py",
        "updated\n",
    )

    result = editor.apply(
        proposal,
        approved=True,
    )

    assert source.read_bytes() == b"updated\n"
    assert result["path"] == "main.py"

    assert result["sha256"] == hashlib.sha256(
        b"updated\n"
    ).hexdigest()


def test_apply_rejects_stale_file_hash(tmp_path):
    source = tmp_path / "main.py"
    source.write_bytes(b"original\n")

    editor = FileEditor(tmp_path)

    proposal = create_proposal(
        tmp_path,
        "main.py",
        "updated\n",
    )

    # Simulate another process modifying the file.
    source.write_bytes(b"changed externally\n")

    with pytest.raises(
        WorkspaceError,
        match="File has changed",
    ):
        editor.apply(
            proposal,
            approved=True,
        )

    assert source.read_bytes() == b"changed externally\n"


def test_editor_rejects_sensitive_files(tmp_path):
    secret = tmp_path / ".env"
    secret.write_bytes(b"SECRET=value")

    editor = FileEditor(tmp_path)

    proposal = create_proposal(
        tmp_path,
        ".env",
        "SECRET=changed",
    )

    with pytest.raises(WorkspaceAccessError):
        editor.preview(proposal)


def test_editor_rejects_path_traversal(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_bytes(b"private")

    editor = FileEditor(tmp_path)

    proposal = create_proposal(
        tmp_path,
        "../outside.txt",
        "changed",
    )

    with pytest.raises(WorkspaceAccessError):
        editor.preview(proposal)


def test_editor_rejects_oversized_proposed_content(tmp_path):
    source = tmp_path / "main.py"
    source.write_bytes(b"small\n")

    editor = FileEditor(
        tmp_path,
        max_file_bytes=10,
    )

    proposal = create_proposal(
        tmp_path,
        "main.py",
        "A" * 20,
    )

    with pytest.raises(
        WorkspaceError,
        match="exceeds",
    ):
        editor.apply(
            proposal,
            approved=True,
        )

    assert source.read_bytes() == b"small\n"


def test_unchanged_proposal_does_not_modify_file(tmp_path):
    source = tmp_path / "main.py"
    source.write_bytes(b"print('Hello')\n")

    editor = FileEditor(tmp_path)

    proposal = create_proposal(
        tmp_path,
        "main.py",
        "print('Hello')\n",
    )

    result = editor.apply(
        proposal,
        approved=True,
    )

    assert source.read_bytes() == b"print('Hello')\n"
    assert result["path"] == "main.py"