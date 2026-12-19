import hashlib
import os
import tempfile
from difflib import unified_diff
from pathlib import Path
from typing import TypedDict

from forgecode.core.exceptions import (
    ApprovalRequiredError,
    WorkspaceError,
)
from forgecode.tools.edit_schemas import FileEditProposal
from forgecode.tools.filesystem import FileSystemTools


class FileEditPreview(TypedDict):
    path: str
    current_sha256: str
    diff: str
    has_changes: bool


class FileEditResult(TypedDict):
    path: str
    sha256: str


class FileEditor:
    """Generate and apply approved workspace file edits."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        max_file_bytes: int = 256 * 1024,
    ) -> None:
        self.filesystem = FileSystemTools(
            workspace_root,
            max_read_bytes=max_file_bytes,
        )

        self.max_file_bytes = max_file_bytes
        self.root = self.filesystem.root

    @staticmethod
    def _calculate_hash(content: str) -> str:
        """Calculate the SHA-256 hash of UTF-8 content."""

        return hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

    def _read_current_file(self, path: str) -> str:
        """Read an existing permitted workspace file."""

        return self.filesystem.read_file(path)

    def preview(
        self,
        proposal: FileEditProposal,
    ) -> FileEditPreview:
        """Generate a diff without modifying the file."""

        current_content = self._read_current_file(
            proposal.path
        )

        current_hash = self._calculate_hash(
            current_content
        )

        if current_hash != proposal.expected_sha256.lower():
            raise WorkspaceError(
                "File has changed since the edit proposal was created."
            )

        diff = "".join(
            unified_diff(
                current_content.splitlines(keepends=True),
                proposal.new_content.splitlines(keepends=True),
                fromfile=f"a/{proposal.path}",
                tofile=f"b/{proposal.path}",
            )
        )

        return {
            "path": proposal.path,
            "current_sha256": current_hash,
            "diff": diff,
            "has_changes": current_content != proposal.new_content,
        }

    def apply(
        self,
        proposal: FileEditProposal,
        *,
        approved: bool = False,
    ) -> FileEditResult:
        """Apply a file edit only after explicit approval."""

        if not approved:
            raise ApprovalRequiredError(
                "Human approval is required before applying file edits."
            )

        new_content = proposal.new_content.encode("utf-8")

        if len(new_content) > self.max_file_bytes:
            raise WorkspaceError(
                "Proposed content exceeds the permitted file size."
            )

        # Revalidate the current file and generate its preview.
        preview = self.preview(proposal)

        if not preview["has_changes"]:
            return {
                "path": proposal.path,
                "sha256": preview["current_sha256"],
            }

        target = self.filesystem.boundary.resolve_path(
            proposal.path,
            must_exist=True,
        )

        if not target.is_file():
            raise WorkspaceError(
                "The requested workspace path is not a file."
            )

        temporary_path: Path | None = None

        try:
            # Create the temporary file in the target directory.
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_file.write(new_content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())

                temporary_path = Path(temporary_file.name)

            # Replace the original file atomically.
            os.replace(temporary_path, target)

        except OSError as exc:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

            raise WorkspaceError(
                "Could not apply the approved file edit."
            ) from exc

        return {
            "path": proposal.path,
            "sha256": hashlib.sha256(new_content).hexdigest(),
        }