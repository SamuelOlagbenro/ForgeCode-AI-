"""Build bounded, workspace-safe source context from test failures."""

from __future__ import annotations

import ast
from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from forgecode.repository.source_reader import (
    RepositorySourceBundle,
    RepositorySourceReader,
)
from forgecode.tools.filesystem import FileSystemTools


class FailureContext(BaseModel):
    """Structured engineering context for investigating test failures."""

    model_config = ConfigDict(extra="forbid")

    summary: str
    failure_analysis: dict[str, Any]
    failed_test_ids: list[str] = Field(default_factory=list)
    failure_categories: list[str] = Field(default_factory=list)
    relevant_source_files: dict[str, str] = Field(default_factory=dict)
    previous_attempts: list[dict[str, Any]] = Field(default_factory=list)
    recommended_investigations: list[str] = Field(default_factory=list)
    omitted_paths: list[str] = Field(default_factory=list)
    total_source_characters: int = Field(default=0, ge=0)


class FailureContextBuilder:
    """Build bounded context from diagnostics, imports and repository sources.

    Source selection is deliberately conservative:
    - pytest node IDs identify the test files;
    - traceback frames may identify implementation files under Docker's fixed
      ``/workspace`` mount;
    - static AST inspection of test imports finds local modules that are
      relevant even when an assertion failure does not include an application
      traceback frame.

    No repository code is executed during context reconstruction.
    """

    _IGNORED_IMPORT_PARTS = {
        ".git",
        ".venv",
        "venv",
        "env",
        "__pycache__",
        "node_modules",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "dist",
        "build",
    }

    def __init__(
        self,
        source_reader: RepositorySourceReader,
        *,
        max_source_files: int = 10,
        max_previous_attempts: int = 5,
        max_import_candidates: int = 20,
    ) -> None:
        if max_source_files < 1:
            raise ValueError("max_source_files must be positive.")

        if max_previous_attempts < 0:
            raise ValueError("max_previous_attempts cannot be negative.")

        if max_import_candidates < 0:
            raise ValueError("max_import_candidates cannot be negative.")

        self.source_reader = source_reader
        self.max_source_files = max_source_files
        self.max_previous_attempts = max_previous_attempts
        self.max_import_candidates = max_import_candidates

    @staticmethod
    def _safe_relative_path(path: str) -> str | None:
        """Normalize and validate a repository-relative source path."""

        if not isinstance(path, str):
            return None

        normalized_path = path.strip().replace("\\", "/")

        if not normalized_path or "\x00" in normalized_path:
            return None

        parsed = PurePosixPath(normalized_path)

        if (
            parsed.is_absolute()
            or ".." in parsed.parts
            or ":" in normalized_path
        ):
            return None

        return parsed.as_posix()

    @staticmethod
    def _extract_test_paths(test_ids: list[str]) -> list[str]:
        """Extract unique safe file paths from pytest node IDs."""

        paths: list[str] = []
        seen: set[str] = set()

        for test_id in test_ids:
            raw_path = test_id.split("::", maxsplit=1)[0]
            path = FailureContextBuilder._safe_relative_path(raw_path)

            if path is None or path in seen:
                continue

            paths.append(path)
            seen.add(path)

        return paths

    @staticmethod
    def _extract_findings(
        analysis: dict[str, Any],
    ) -> tuple[list[str], list[str], list[str]]:
        """Extract test IDs, categories and investigation guidance."""

        findings = analysis.get("findings", [])

        if not isinstance(findings, list):
            raise ValueError("Failure findings must be a list.")

        test_ids: list[str] = []
        categories: set[str] = set()
        investigations: list[str] = []

        for finding in findings:
            if not isinstance(finding, dict):
                continue

            test_id = finding.get("test_id")
            category = finding.get("category")
            investigation = finding.get("recommended_investigation")

            if isinstance(test_id, str) and test_id:
                test_ids.append(test_id)

            if isinstance(category, str) and category:
                categories.add(category)

            if isinstance(investigation, str) and investigation:
                investigations.append(investigation)

        return (
            list(dict.fromkeys(test_ids)),
            sorted(categories),
            list(dict.fromkeys(investigations)),
        )

    def _extract_failure_source_paths(
        self,
        analysis: dict[str, Any],
    ) -> list[str]:
        """Read workspace-relative implementation paths from findings."""

        findings = analysis.get("findings", [])
        if not isinstance(findings, list):
            return []

        paths: list[str] = []
        for finding in findings:
            if not isinstance(finding, dict):
                continue

            source_paths = finding.get("source_paths", [])
            if not isinstance(source_paths, list):
                continue

            for raw_path in source_paths:
                if not isinstance(raw_path, str):
                    continue
                path = self._safe_relative_path(raw_path)
                if path is not None:
                    paths.append(path)

        return list(dict.fromkeys(paths))

    @staticmethod
    def _module_parts(module: str | None) -> list[str] | None:
        """Convert a static Python module name into safe path components."""

        if not module:
            return []

        parts = module.split(".")
        if not all(part.isidentifier() for part in parts):
            return None
        return parts

    def _test_import_modules(self, test_path: str, source: str) -> list[list[str]]:
        """Extract absolute and relative import module paths from a test."""

        try:
            tree = ast.parse(source, filename=test_path)
        except (SyntaxError, ValueError):
            return []

        parent_parts = test_path.split("/")[:-1]
        modules: list[list[str]] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    parts = self._module_parts(alias.name)
                    if parts:
                        modules.append(parts)

            elif isinstance(node, ast.ImportFrom):
                if node.level == 0:
                    base_parts: list[str] = []
                else:
                    trim_count = max(0, node.level - 1)
                    base_parts = parent_parts[: max(0, len(parent_parts) - trim_count)]

                imported_module = self._module_parts(node.module)
                if imported_module is None:
                    continue

                combined = [*base_parts, *imported_module]
                if combined:
                    modules.append(combined)

                # ``from package import submodule`` may point to a module file
                # alongside the package's __init__.py. Candidate existence
                # checks below prevent symbol names from becoming false files.
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    alias_parts = self._module_parts(alias.name)
                    if alias_parts:
                        candidate = [*combined, *alias_parts]
                        if candidate:
                            modules.append(candidate)

        return modules

    def _discover_local_import_paths(self, test_paths: list[str]) -> list[str]:
        """Resolve test imports to existing Python files within the workspace."""

        if self.max_import_candidates == 0:
            return []

        filesystem = getattr(self.source_reader, "filesystem", None)

        # Import discovery is only enabled for the real workspace-backed reader.
        if not isinstance(filesystem, FileSystemTools):
            return []

        root = filesystem.root
        boundary = filesystem.boundary

        discovered: list[str] = []
        seen: set[str] = set(test_paths)

        for test_path in test_paths:
            try:
                source = filesystem.read_file(test_path)
            except Exception:
                continue

            for module_parts in self._test_import_modules(test_path, source):
                if not module_parts:
                    continue

                # Try both module.py and package/__init__.py. The paths are
                # resolved by WorkspaceBoundary before they are considered.
                candidates = [
                    "/".join(module_parts) + ".py",
                    "/".join([*module_parts, "__init__.py"]),
                ]

                for candidate in candidates:
                    safe_candidate = self._safe_relative_path(candidate)
                    if safe_candidate is None:
                        continue

                    parts = PurePosixPath(safe_candidate).parts
                    if any(
                        part.casefold() in self._IGNORED_IMPORT_PARTS
                        for part in parts
                    ):
                        continue

                    try:
                        resolved = boundary.resolve_path(
                            safe_candidate,
                            must_exist=True,
                        )
                        if not resolved.is_file():
                            continue
                        relative = resolved.relative_to(root).as_posix()
                    except Exception:
                        # Import targets are untrusted source-derived candidates;
                        # missing, excluded or unsafe paths are simply skipped.
                        continue

                    if relative in seen:
                        continue

                    seen.add(relative)
                    discovered.append(relative)

                    if len(discovered) >= self.max_import_candidates:
                        return discovered

        return discovered

    def _read_source_bundle(
        self,
        paths: list[str],
    ) -> RepositorySourceBundle:
        """Read sources while isolating missing or unreadable candidates.

        The production RepositorySourceReader exposes its secured filesystem.
        Reading through that same boundary one file at a time prevents a stale
        pytest node ID or one unreadable candidate from aborting the entire
        failure-context build. Lightweight test doubles retain the reader's
        bulk ``read_files`` contract.
        """

        filesystem = getattr(self.source_reader, "filesystem", None)

        if not isinstance(filesystem, FileSystemTools):
            return self.source_reader.read_files(
                paths[: self.max_source_files]
            )

        reader_max_files = getattr(
            self.source_reader,
            "max_files",
            self.max_source_files,
        )
        reader_max_characters = getattr(
            self.source_reader,
            "max_total_characters",
            40_000,
        )
        file_limit = min(self.max_source_files, reader_max_files)

        files: dict[str, str] = {}
        omitted_paths: list[str] = []
        total_characters = 0

        for path in paths:
            if len(files) >= file_limit:
                omitted_paths.append(path)
                continue

            try:
                content = filesystem.read_file(path)
            except Exception:
                omitted_paths.append(path)
                continue

            if total_characters + len(content) > reader_max_characters:
                omitted_paths.append(path)
                continue

            files[path] = content
            total_characters += len(content)

        return {
            "files": files,
            "total_characters": total_characters,
            "omitted_paths": omitted_paths,
        }

    def build(
        self,
        failure_analysis: dict[str, Any],
        *,
        previous_attempts: list[dict[str, Any]] | None = None,
        additional_source_paths: list[str] | None = None,
    ) -> FailureContext:
        """Construct bounded failure context without modifying repository files."""

        if not isinstance(failure_analysis, dict):
            raise ValueError("Failure analysis must be a dictionary.")

        if failure_analysis.get("status") != "analyzed":
            raise ValueError(
                "Failure context requires an analyzed failure result."
            )

        test_ids, categories, investigations = self._extract_findings(
            failure_analysis
        )

        test_paths = self._extract_test_paths(test_ids)
        diagnostic_paths = self._extract_failure_source_paths(failure_analysis)

        explicit_paths: list[str] = []
        for path in additional_source_paths or []:
            safe_path = self._safe_relative_path(path)
            if safe_path is not None:
                explicit_paths.append(safe_path)

        explicit_paths = list(dict.fromkeys(explicit_paths))
        imported_paths = self._discover_local_import_paths(test_paths)

        # Keep the original test-file ordering for compatibility, then add
        # traceback, explicitly requested and statically imported source files.
        # The source-file limit remains deterministic and bounded.
        source_paths = list(dict.fromkeys([
            *test_paths,
            *diagnostic_paths,
            *explicit_paths,
            *imported_paths,
        ]))

        source_bundle = self._read_source_bundle(source_paths)

        attempts = previous_attempts or []
        if self.max_previous_attempts == 0:
            bounded_attempts = []
        else:
            bounded_attempts = attempts[-self.max_previous_attempts:]

        return FailureContext(
            summary=str(failure_analysis.get("summary", "")),
            failure_analysis=failure_analysis,
            failed_test_ids=test_ids,
            failure_categories=categories,
            relevant_source_files=source_bundle["files"],
            previous_attempts=bounded_attempts,
            recommended_investigations=investigations,
            omitted_paths=source_bundle["omitted_paths"],
            total_source_characters=source_bundle["total_characters"],
        )
