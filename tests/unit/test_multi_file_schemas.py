import hashlib

import pytest
from pydantic import ValidationError

from forgecode.tools.edit_schemas import FileEditProposal
from forgecode.tools.multi_file_schemas import (
    FileEditPreviewItem,
    FileEditResultItem,
    MultiFileEditPreview,
    MultiFileEditProposal,
    MultiFileEditResult,
)


def create_edit(path: str) -> FileEditProposal:
    """Create a valid file-edit proposal."""

    return FileEditProposal(
        path=path,
        expected_sha256=hashlib.sha256(b"original").hexdigest(),
        new_content="updated",
        reason="Update source file.",
    )


def test_multi_file_proposal_accepts_valid_edits():
    proposal = MultiFileEditProposal(
        edits=[
            create_edit("main.py"),
            create_edit("auth.py"),
        ]
    )

    assert len(proposal.edits) == 2


def test_multi_file_proposal_rejects_empty_edits():
    with pytest.raises(ValidationError):
        MultiFileEditProposal(edits=[])


def test_multi_file_proposal_rejects_duplicate_paths():
    with pytest.raises(ValidationError, match="Duplicate file path"):
        MultiFileEditProposal(
            edits=[
                create_edit("main.py"),
                create_edit("main.py"),
            ]
        )


def test_multi_file_proposal_rejects_case_insensitive_duplicates():
    with pytest.raises(ValidationError, match="Duplicate file path"):
        MultiFileEditProposal(
            edits=[
                create_edit("Main.py"),
                create_edit("main.py"),
            ]
        )


def test_multi_file_proposal_rejects_more_than_eight_files():
    with pytest.raises(ValidationError):
        MultiFileEditProposal(
            edits=[
                create_edit(f"module_{index}.py")
                for index in range(9)
            ]
        )


def test_multi_file_proposal_rejects_unexpected_fields():
    with pytest.raises(ValidationError):
        MultiFileEditProposal.model_validate(
            {
                "edits": [create_edit("main.py").model_dump()],
                "unexpected": "value",
            }
        )


def test_multi_file_preview_validates_file_counts():
    preview = MultiFileEditPreview(
        files=[
            FileEditPreviewItem(
                path="main.py",
                current_sha256=hashlib.sha256(b"original").hexdigest(),
                diff="-old\n+new\n",
                has_changes=True,
            ),
            FileEditPreviewItem(
                path="auth.py",
                current_sha256=hashlib.sha256(b"original").hexdigest(),
                diff="",
                has_changes=False,
            ),
        ],
        total_files=2,
        changed_files=1,
        unchanged_files=1,
    )

    assert preview.changed_files == 1
    assert preview.unchanged_files == 1


def test_multi_file_preview_rejects_inconsistent_counts():
    with pytest.raises(ValidationError, match="changed_files"):
        MultiFileEditPreview(
            files=[
                FileEditPreviewItem(
                    path="main.py",
                    current_sha256=hashlib.sha256(
                        b"original"
                    ).hexdigest(),
                    diff="-old\n+new\n",
                    has_changes=True,
                )
            ],
            total_files=1,
            changed_files=0,
            unchanged_files=1,
        )


def test_multi_file_result_accepts_successful_transaction():
    result = MultiFileEditResult(
        status="applied",
        files=[
            FileEditResultItem(
                path="main.py",
                sha256=hashlib.sha256(b"updated").hexdigest(),
            )
        ],
        total_files=1,
        changed_files=1,
    )

    assert result.status == "applied"


def test_multi_file_result_rejects_inconsistent_total():
    with pytest.raises(ValidationError, match="total_files"):
        MultiFileEditResult(
            status="applied",
            files=[
                FileEditResultItem(
                    path="main.py",
                    sha256=hashlib.sha256(b"updated").hexdigest(),
                )
            ],
            total_files=2,
            changed_files=1,
        )


def test_no_changes_result_requires_zero_changes():
    with pytest.raises(ValidationError, match="no_changes"):
        MultiFileEditResult(
            status="no_changes",
            files=[
                FileEditResultItem(
                    path="main.py",
                    sha256=hashlib.sha256(b"updated").hexdigest(),
                )
            ],
            total_files=1,
            changed_files=1,
        )