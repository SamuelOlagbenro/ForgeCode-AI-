from collections import deque
from pathlib import Path
from typing import Literal, TypedDict

from forgecode.core.exceptions import (
    WorkspaceAccessError,
    WorkspaceError,
)
from forgecode.runtime.sandbox import WorkspaceBoundary


class FileSystemEntry(TypedDict):
    path: str
    kind: Literal["file", "directory"]
    size_bytes: int | None


class DirectoryListing(TypedDict):
    root: str
    entries: list[FileSystemEntry]
    truncated: bool


class FileSystemTools:
    """Provide bounded, read-only access to a project workspace."""

    EXCLUDED_DIRECTORIES = frozenset({
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".tox",
        ".nox",
        "node_modules",
        ".next",
        "dist",
        "build",
        ".idea",
        ".vscode",
        ".cache",
        ".aws",
        ".ssh",
    })

    EXCLUDED_FILES = frozenset({
        ".netrc",
        ".npmrc",
        ".pypirc",
        "credentials",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
    })

    SECRET_SUFFIXES = (
        ".pem",
        ".key",
        ".p12",
        ".pfx",
        ".keystore",
        ".jks",
        ".secret",
    )

    def __init__(
        self,
        workspace_root: Path,
        *,
        max_read_bytes: int = 256 * 1024,
        max_entries: int = 500,
    ) -> None:
        if max_read_bytes < 1:
            raise ValueError("max_read_bytes must be positive.")

        if max_entries < 1:
            raise ValueError("max_entries must be positive.")

        self.boundary = WorkspaceBoundary(workspace_root)
        self.root = self.boundary.root
        self.max_read_bytes = max_read_bytes
        self.max_entries = max_entries

    @classmethod
    def _is_sensitive_file(cls, filename: str) -> bool:
        name = filename.casefold()

        if name.startswith(".env"):
            return True

        if name in cls.EXCLUDED_FILES:
            return True

        if name == "secrets" or name.startswith("secrets."):
            return True

        if name == "credentials" or name.startswith("credentials."):
            return True

        return name.endswith(cls.SECRET_SUFFIXES)

    @classmethod
    def _is_excluded_path(cls, path: Path) -> bool:
        parts = [part.casefold() for part in path.parts]

        if any(part in cls.EXCLUDED_DIRECTORIES for part in parts):
            return True

        return cls._is_sensitive_file(path.name)

    def list_directory(
        self,
        relative_path: str = ".",
        *,
        recursive: bool = False,
        max_entries: int | None = None,
    ) -> DirectoryListing:
        """List workspace entries without following symbolic links."""

        limit = (
            self.max_entries
            if max_entries is None
            else max_entries
        )

        if limit < 1 or limit > self.max_entries:
            raise WorkspaceError(
                f"max_entries must be between 1 and {self.max_entries}."
            )

        directory = self.boundary.resolve_path(
            relative_path,
            must_exist=True,
            allow_root=True,
        )

        if self._is_excluded_path(directory.relative_to(self.root)):
            raise WorkspaceAccessError(
                "Access to excluded directories is not permitted."
            )

        if not directory.is_dir():
            raise WorkspaceError("Requested path is not a directory.")

        relative_root = directory.relative_to(self.root).as_posix()
        relative_root = relative_root or "."

        entries: list[FileSystemEntry] = []
        pending = deque([directory])
        truncated = False

        while pending:
            current = pending.popleft()

            try:
                children = sorted(
                    current.iterdir(),
                    key=lambda child: child.name.casefold(),
                )

                for child in children:
                    # Never follow symbolic links during repository listing.
                    if child.is_symlink():
                        continue

                    relative_child = child.relative_to(self.root)

                    if self._is_excluded_path(relative_child):
                        continue

                    if child.is_dir():
                        kind: Literal["file", "directory"] = "directory"
                        size_bytes = None

                    elif child.is_file():
                        kind = "file"
                        size_bytes = child.stat().st_size

                    else:
                        continue

                    if len(entries) >= limit:
                        truncated = True
                        pending.clear()
                        break

                    entries.append({
                        "path": relative_child.as_posix(),
                        "kind": kind,
                        "size_bytes": size_bytes,
                    })

                    if recursive and kind == "directory":
                        pending.append(child)

            except OSError as exc:
                raise WorkspaceError(
                    f"Could not inspect directory: {current}"
                ) from exc

        return {
            "root": relative_root,
            "entries": entries,
            "truncated": truncated,
        }

    def read_file(self, relative_path: str) -> str:
        """Read a bounded UTF-8 text file inside the workspace."""

        file_path = self.boundary.resolve_path(
            relative_path,
            must_exist=True,
        )

        if self._is_excluded_path(file_path.relative_to(self.root)):
            raise WorkspaceAccessError(
                "Reading sensitive or excluded files is not permitted."
            )

        if not file_path.is_file():
            raise WorkspaceError("Requested path is not a file.")

        try:
            with file_path.open("rb") as file:
                content = file.read(self.max_read_bytes + 1)

        except OSError as exc:
            raise WorkspaceError(
                f"Could not read workspace file: {relative_path}"
            ) from exc

        if len(content) > self.max_read_bytes:
            raise WorkspaceError(
                f"File exceeds the {self.max_read_bytes}-byte read limit."
            )

        if b"\x00" in content:
            raise WorkspaceError(
                "Binary files are not supported by the text reader."
            )

        try:
            return content.decode("utf-8")

        except UnicodeDecodeError as exc:
            raise WorkspaceError(
                "File is not valid UTF-8 text."
            ) from exc