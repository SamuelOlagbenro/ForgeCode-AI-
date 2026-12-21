from __future__ import annotations

from pathlib import Path
from typing import TypedDict

from forgecode.repository.analyzer import RepositoryAnalyzer
from forgecode.repository.indexer import RepositoryIndexer


class RepositoryContext(TypedDict):
    """Precisely typed repository context for ForgeAgent."""

    summary: dict[str, object]
    indexed_file_count: int
    file_paths: list[str]
    file_paths_truncated: bool


class RepositoryContextBuilder:
    """Build bounded, structured context for ForgeAgent."""

    def __init__(
        self,
        root: Path,
        *,
        max_paths: int = 200,
    ) -> None:
        if max_paths < 1:
            raise ValueError("max_paths must be positive.")

        self.root = root
        self.max_paths = max_paths

    def build(self) -> RepositoryContext:
        """Combine repository metadata into an LLM-friendly context."""

        files = RepositoryIndexer(self.root).index()

        analyzer = RepositoryAnalyzer(files)
        summary = analyzer.to_dict()

        paths = [item.path for item in files[: self.max_paths]]

        return {
            "summary": summary,
            "indexed_file_count": len(files),
            "file_paths": paths,
            "file_paths_truncated": len(files) > self.max_paths,
        }
