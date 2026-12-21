from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import TypedDict

from forgecode.core.exceptions import WorkspaceError
from forgecode.tools.filesystem import FileSystemTools


class WorkspaceSnapshotInfo(TypedDict):
    root: Path
    included_files: list[str]
    omitted_files: list[str]
    total_bytes: int


class WorkspaceSnapshotBuilder:
    """Create a bounded temporary copy of permitted workspace files."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        max_files: int = 500,
        max_file_bytes: int = 256 * 1024,
        max_total_bytes: int = 20 * 1024 * 1024,
        max_entries: int = 2000,
    ) -> None:
        limits = {
            "max_files": max_files,
            "max_file_bytes": max_file_bytes,
            "max_total_bytes": max_total_bytes,
            "max_entries": max_entries,
        }

        for name, value in limits.items():
            if value < 1:
                raise ValueError(f"{name} must be positive.")

        self.max_files = max_files
        self.max_file_bytes = max_file_bytes
        self.max_total_bytes = max_total_bytes
        self.max_entries = max_entries

        self.filesystem = FileSystemTools(
            workspace_root,
            max_read_bytes=max_file_bytes,
            max_entries=max_entries,
        )

    @contextmanager
    def create(self) -> Iterator[WorkspaceSnapshotInfo]:
        """Build a sanitized snapshot and remove it after execution."""

        temporary = TemporaryDirectory(prefix="forgecode-execution-")

        try:
            snapshot_root = Path(temporary.name)

            listing = self.filesystem.list_directory(
                ".",
                recursive=True,
                max_entries=self.max_entries,
            )

            if listing["truncated"]:
                raise WorkspaceError(
                    "Workspace exceeds the execution snapshot entry limit."
                )

            directories = [
                entry["path"]
                for entry in listing["entries"]
                if entry["kind"] == "directory"
            ]

            files = [entry for entry in listing["entries"] if entry["kind"] == "file"]

            # Create directories without following source symlinks.
            for directory in sorted(
                directories,
                key=lambda value: value.count("/"),
            ):
                target = snapshot_root.joinpath(*PurePosixPath(directory).parts)
                target.mkdir(parents=True, exist_ok=True)

            included_files: list[str] = []
            omitted_files: list[str] = []
            total_bytes = 0

            for entry in sorted(
                files,
                key=lambda item: item["path"],
            ):
                relative_path = entry["path"]
                size = entry["size_bytes"] or 0

                if len(included_files) >= self.max_files:
                    omitted_files.append(relative_path)
                    continue

                if size > self.max_file_bytes:
                    omitted_files.append(relative_path)
                    continue

                if total_bytes + size > self.max_total_bytes:
                    omitted_files.append(relative_path)
                    continue

                try:
                    content = self.filesystem.read_file(relative_path)
                except WorkspaceError:
                    # Binary, unreadable and excluded files are omitted.
                    omitted_files.append(relative_path)
                    continue

                data = content.encode("utf-8")

                if len(data) > self.max_file_bytes:
                    omitted_files.append(relative_path)
                    continue

                if total_bytes + len(data) > self.max_total_bytes:
                    omitted_files.append(relative_path)
                    continue

                target = snapshot_root.joinpath(*PurePosixPath(relative_path).parts)

                target.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                target.write_bytes(data)

                included_files.append(relative_path)
                total_bytes += len(data)

            yield {
                "root": snapshot_root,
                "included_files": included_files,
                "omitted_files": omitted_files,
                "total_bytes": total_bytes,
            }

        finally:
            temporary.cleanup()
