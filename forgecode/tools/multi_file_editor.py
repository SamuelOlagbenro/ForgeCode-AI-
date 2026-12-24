import hashlib
import os
import stat
import tempfile
from pathlib import Path

from forgecode.core.exceptions import (
    ApprovalRequiredError,
    WorkspaceError,
)
from forgecode.tools.file_editor import FileEditor
from forgecode.tools.multi_file_schemas import (
    FileEditPreviewItem,
    FileEditResultItem,
    MultiFileEditPreview,
    MultiFileEditProposal,
    MultiFileEditResult,
)


class MultiFileEditor:
    """Preview and apply coordinated multi-file editing transactions."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        max_file_bytes: int = 256 * 1024,
    ) -> None:
        self.file_editor = FileEditor(
            workspace_root,
            max_file_bytes=max_file_bytes,
        )

        self.filesystem = self.file_editor.filesystem
        self.root = self.file_editor.root
        self.max_file_bytes = max_file_bytes

    @staticmethod
    def _hash(content: bytes) -> str:
        """Calculate a SHA-256 hash."""

        return hashlib.sha256(content).hexdigest()

    def preview(
        self,
        proposal: MultiFileEditProposal,
    ) -> MultiFileEditPreview:
        """Validate and preview every proposed file change."""

        previews: list[FileEditPreviewItem] = []

        for edit in proposal.edits:
            file_preview = self.file_editor.preview(edit)

            previews.append(
                FileEditPreviewItem(
                    path=file_preview["path"],
                    current_sha256=file_preview["current_sha256"],
                    diff=file_preview["diff"],
                    has_changes=file_preview["has_changes"],
                )
            )

        changed = sum(
            1 for item in previews if item.has_changes
        )

        return MultiFileEditPreview(
            files=previews,
            total_files=len(previews),
            changed_files=changed,
            unchanged_files=len(previews) - changed,
        )

    def _stage_file(
        self,
        target: Path,
        content: bytes,
        original_mode: int,
    ) -> Path:
        """Write proposed content to a temporary file."""

        temporary_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".forgecode.tmp",
                delete=False,
            ) as temporary_file:
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
                temporary_path = Path(temporary_file.name)

            os.chmod(temporary_path, original_mode)

            return temporary_path

        except OSError as exc:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

            raise WorkspaceError(
                f"Could not stage workspace file: {target.name}"
            ) from exc

    def _restore_file(
        self,
        target: Path,
        original_content: bytes,
        original_mode: int,
    ) -> None:
        """Restore a previously modified file."""

        backup_path = self._stage_file(
            target,
            original_content,
            original_mode,
        )

        try:
            os.replace(backup_path, target)
        except OSError:
            backup_path.unlink(missing_ok=True)
            raise

    def apply(
        self,
        proposal: MultiFileEditProposal,
        *,
        approved: bool = False,
    ) -> MultiFileEditResult:
        """Apply all approved file edits with rollback on failure."""

        if not approved:
            raise ApprovalRequiredError(
                "Human approval is required before applying file edits."
            )

        # Validate every proposal before staging or modifying anything.
        preview = self.preview(proposal)

        if preview.changed_files == 0:
            return MultiFileEditResult(
                status="no_changes",
                files=[
                    FileEditResultItem(
                        path=item.path,
                        sha256=item.current_sha256,
                    )
                    for item in preview.files
                ],
                total_files=preview.total_files,
                changed_files=0,
            )

        staged: list[tuple[Path, Path]] = []
        originals: dict[Path, tuple[bytes, int]] = {}
        replaced: list[Path] = []

        try:
            # Read and stage every changed file before replacing anything.
            for edit, item in zip(
                proposal.edits,
                preview.files,
                strict=True,
            ):
                target = self.filesystem.boundary.resolve_path(
                    edit.path,
                    must_exist=True,
                )

                if not target.is_file():
                    raise WorkspaceError(
                        f"Workspace path is not a file: {edit.path}"
                    )

                if not item.has_changes:
                    continue

                original_content = target.read_bytes()
                current_hash = self._hash(original_content)

                if current_hash != edit.expected_sha256.lower():
                    raise WorkspaceError(
                        f"File changed during transaction preparation: "
                        f"{edit.path}"
                    )

                new_content = edit.new_content.encode("utf-8")

                if len(new_content) > self.max_file_bytes:
                    raise WorkspaceError(
                        f"Proposed content exceeds the permitted size: "
                        f"{edit.path}"
                    )

                original_mode = stat.S_IMODE(target.stat().st_mode)

                staged_path = self._stage_file(
                    target,
                    new_content,
                    original_mode,
                )

                staged.append((staged_path, target))

                originals[target] = (
                    original_content,
                    original_mode,
                )

            # Recheck all original hashes immediately before replacement.
            for edit, item in zip(
                proposal.edits,
                preview.files,
                strict=True,
            ):
                if not item.has_changes:
                    continue

                target = self.filesystem.boundary.resolve_path(
                    edit.path,
                    must_exist=True,
                )

                if self._hash(target.read_bytes()) != edit.expected_sha256.lower():
                    raise WorkspaceError(
                        f"File changed before transaction commit: "
                        f"{edit.path}"
                    )

            # Replace staged files one by one.
            for staged_path, target in staged:
                os.replace(staged_path, target)
                replaced.append(target)

            results = [
                FileEditResultItem(
                    path=edit.path,
                    sha256=self._hash(
                        edit.new_content.encode("utf-8")
                    ),
                )
                for edit in proposal.edits
            ]

            return MultiFileEditResult(
                status="applied",
                files=results,
                total_files=len(results),
                changed_files=preview.changed_files,
            )

        except Exception as exc:
            rollback_errors: list[str] = []

            # Restore files that were successfully replaced.
            for target in reversed(replaced):
                original_content, original_mode = originals[target]

                try:
                    self._restore_file(
                        target,
                        original_content,
                        original_mode,
                    )
                except Exception:
                    rollback_errors.append(str(target))

            if rollback_errors:
                raise WorkspaceError(
                    "Transaction failed and rollback was incomplete. "
                    f"Files requiring recovery: {rollback_errors}"
                ) from exc

            if isinstance(exc, WorkspaceError):
                raise

            raise WorkspaceError(
                "Multi-file editing transaction failed. "
                "Previously replaced files were restored."
            ) from exc

        finally:
            # Remove any staged files that were not consumed.
            for staged_path, _ in staged:
                staged_path.unlink(missing_ok=True)