from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from forgecode.tools.filesystem import FileSystemTools


class TestDiscoveryResult(BaseModel):
    """Structured result of repository test discovery."""
    __test__ = False

    model_config = ConfigDict(extra="forbid")

    framework: Literal["pytest", "none"]
    test_files: list[str] = Field(default_factory=list)
    total_discovered: int = Field(default=0, ge=0)
    truncated: bool = False
    warnings: list[str] = Field(default_factory=list)


class TestDiscovery:
    __test__ = False
    """Discover test files using the secured workspace filesystem."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        max_test_files: int = 200,
        max_entries: int = 2000,
    ) -> None:
        if max_test_files < 1:
            raise ValueError("max_test_files must be positive.")

        if max_entries < 1:
            raise ValueError("max_entries must be positive.")

        self.filesystem = FileSystemTools(
            workspace_root,
            max_entries=max_entries,
        )
        self.max_test_files = max_test_files

    @staticmethod
    def _is_test_file(path: str) -> bool:
        """Recognize conventional Python test filenames."""

        name = Path(path).name.casefold()

        return (
            name.startswith("test_") and name.endswith(".py")
        ) or (
            name.endswith("_test.py")
        )

    def discover(self) -> TestDiscoveryResult:
        """Find Python test files without reading or executing their contents."""

        listing = self.filesystem.list_directory(
            ".",
            recursive=True,
        )

        candidates = sorted(
            entry["path"]
            for entry in listing["entries"]
            if entry["kind"] == "file"
            and self._is_test_file(entry["path"])
        )

        truncated = listing["truncated"] or (
            len(candidates) > self.max_test_files
        )

        test_files = candidates[: self.max_test_files]
        warnings: list[str] = []

        if listing["truncated"]:
            warnings.append(
                "Workspace listing reached its entry limit; "
                "additional tests may not have been discovered."
            )

        if len(candidates) > self.max_test_files:
            warnings.append(
                "Test discovery reached its configured file limit."
            )

        return TestDiscoveryResult(
            framework="pytest" if test_files else "none",
            test_files=test_files,
            total_discovered=len(test_files),
            truncated=truncated,
            warnings=warnings,
        )
