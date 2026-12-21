from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path

IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
}

IGNORED_FILES = {
    ".env",
    ".env.local",
    ".env.production",
}

MAX_FILES = 5000


@dataclass(frozen=True)
class RepositoryFile:
    path: str
    extension: str
    size_bytes: int


class RepositoryIndexer:
    """Build a safe, metadata-only index of a local repository."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

        if not self.root.is_dir():
            raise ValueError("Repository root must be an existing directory.")

    def index(self) -> list[RepositoryFile]:
        indexed_files: list[RepositoryFile] = []

        for current_root, directories, filenames in os.walk(
            self.root,
            followlinks=False,
        ):
            current_path = Path(current_root)

            directories[:] = [
                name
                for name in directories
                if name not in IGNORED_DIRECTORIES
                and not (current_path / name).is_symlink()
            ]

            for filename in filenames:
                if filename in IGNORED_FILES:
                    continue

                file_path = current_path / filename

                if file_path.is_symlink() or not file_path.is_file():
                    continue

                try:
                    resolved_path = file_path.resolve(strict=True)
                    resolved_path.relative_to(self.root)

                    relative_path = resolved_path.relative_to(self.root).as_posix()

                    indexed_files.append(
                        RepositoryFile(
                            path=relative_path,
                            extension=file_path.suffix.lower(),
                            size_bytes=resolved_path.stat().st_size,
                        )
                    )

                except (OSError, ValueError):
                    continue

                if len(indexed_files) >= MAX_FILES:
                    return indexed_files

        return sorted(indexed_files, key=lambda item: item.path)

    def to_dict(self) -> list[dict[str, str | int]]:
        return [asdict(item) for item in self.index()]
