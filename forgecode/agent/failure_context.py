from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from forgecode.repository.source_reader import RepositorySourceReader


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
    """Build bounded context from failure diagnostics and repository sources."""

    def __init__(
        self,
        source_reader: RepositorySourceReader,
        *,
        max_source_files: int = 10,
        max_previous_attempts: int = 5,
    ) -> None:
        if max_source_files < 1:
            raise ValueError("max_source_files must be positive.")

        if max_previous_attempts < 0:
            raise ValueError("max_previous_attempts cannot be negative.")

        self.source_reader = source_reader
        self.max_source_files = max_source_files
        self.max_previous_attempts = max_previous_attempts

    @staticmethod
    def _safe_relative_path(path: str) -> str | None:
        """Normalize and validate a repository-relative source path."""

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

        return normalized_path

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

        source_paths = self._extract_test_paths(test_ids)

        if additional_source_paths:
            for path in additional_source_paths:
                safe_path = self._safe_relative_path(path)

                if safe_path is not None:
                    source_paths.append(safe_path)

        source_paths = list(dict.fromkeys(source_paths))

        source_bundle = self.source_reader.read_files(
            source_paths[: self.max_source_files]
        )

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
