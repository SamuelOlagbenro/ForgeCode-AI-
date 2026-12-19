from pathlib import Path, PurePosixPath, PureWindowsPath

from forgecode.core.exceptions import (
    WorkspaceAccessError,
    WorkspaceError,
)


class WorkspaceBoundary:
    """Restrict filesystem access to a designated workspace."""

    def __init__(self, workspace_root: Path) -> None:
        self.root = Path(workspace_root).expanduser().resolve()

        self.root.mkdir(parents=True, exist_ok=True)

        if not self.root.is_dir():
            raise WorkspaceError(
                "Workspace root must be a directory."
            )

    def resolve_path(
        self,
        relative_path: str,
        *,
        must_exist: bool = False,
        allow_root: bool = False,
    ) -> Path:
        """Resolve a path while enforcing workspace boundaries."""

        if not isinstance(relative_path, str):
            raise WorkspaceError("Workspace path must be a string.")

        if "\x00" in relative_path:
            raise WorkspaceError("Null bytes are not permitted in paths.")

        if not relative_path.strip():
            raise WorkspaceError("Workspace path cannot be empty.")

        posix_path = PurePosixPath(
            relative_path.replace("\\", "/")
        )

        windows_path = PureWindowsPath(relative_path)

        # Reject absolute paths and drive-qualified paths.
        if (
            posix_path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
        ):
            raise WorkspaceAccessError(
                "Absolute paths are not permitted."
            )

        # Reject traversal attempts.
        if (
            ".." in posix_path.parts
            or ".." in windows_path.parts
        ):
            raise WorkspaceAccessError(
                "Path traversal is not permitted."
            )

        # Explicitly control access to the workspace root.
        if relative_path in {".", "./", ".\\"}:
            if not allow_root:
                raise WorkspaceError(
                    "Access to the workspace root is not permitted."
                )

            candidate = self.root

        else:
            parts = tuple(
                part
                for part in posix_path.parts
                if part not in {"", "."}
            )

            candidate = self.root.joinpath(*parts).resolve(
                strict=False
            )

        # Resolve symlinks before checking containment.
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise WorkspaceAccessError(
                "Requested path is outside the workspace."
            ) from exc

        if must_exist and not candidate.exists():
            raise WorkspaceError(
                f"Workspace path does not exist: {relative_path}"
            )

        return candidate