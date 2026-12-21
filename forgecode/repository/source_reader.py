from typing import TypedDict

from forgecode.tools.filesystem import FileSystemTools


class RepositorySourceBundle(TypedDict):
    files: dict[str, str]
    total_characters: int
    omitted_paths: list[str]


class RepositorySourceReader:
    """Provide bounded, read-only retrieval of repository source files."""

    def __init__(
        self,
        workspace_root,
        *,
        max_files: int = 10,
        max_file_bytes: int = 64 * 1024,
        max_total_characters: int = 40_000,
    ) -> None:
        if max_files < 1:
            raise ValueError("max_files must be positive.")

        if max_file_bytes < 1:
            raise ValueError("max_file_bytes must be positive.")

        if max_total_characters < 1:
            raise ValueError("max_total_characters must be positive.")

        self.max_files = max_files
        self.max_total_characters = max_total_characters

        self.filesystem = FileSystemTools(
            workspace_root,
            max_read_bytes=max_file_bytes,
        )

    def read_files(self, paths: list[str]) -> RepositorySourceBundle:
        """Read explicitly selected files within configured limits."""

        contents: dict[str, str] = {}
        omitted_paths: list[str] = []
        total_characters = 0
        seen_paths: set[str] = set()

        for path in paths:
            if path in seen_paths:
                continue

            seen_paths.add(path)

            if len(contents) >= self.max_files:
                omitted_paths.append(path)
                continue

            content = self.filesystem.read_file(path)

            remaining = (
                self.max_total_characters - total_characters
            )

            if len(content) > remaining:
                omitted_paths.append(path)
                continue

            contents[path] = content
            total_characters += len(content)

        return {
            "files": contents,
            "total_characters": total_characters,
            "omitted_paths": omitted_paths,
        }
