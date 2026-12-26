"""Deterministic analysis of pytest failures."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from forgecode.testing.result_parser import ParsedTestResult

FailureCategory = Literal[
    "assertion",
    "import",
    "syntax",
    "type",
    "attribute",
    "name",
    "runtime",
    "collection",
    "unknown",
]

_WORKSPACE_FRAME_PATTERN = re.compile(
    r"File\s+[\"'](?P<path>/workspace/[^\"']+\.py)[\"']"
)


class FailureFinding(BaseModel):
    """A classified test failure with supporting diagnostic evidence."""

    model_config = ConfigDict(extra="forbid")

    category: FailureCategory
    test_id: str
    exception_type: str | None = None
    message: str
    likely_cause: str
    evidence: list[str] = Field(default_factory=list)
    recommended_investigation: str
    source_paths: list[str] = Field(default_factory=list)


class FailureAnalysis(BaseModel):
    """Structured analysis of a test execution."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["analyzed", "no_failures", "incomplete"]
    total_failures: int = Field(default=0, ge=0)
    findings: list[FailureFinding] = Field(default_factory=list)
    summary: str = ""


class FailureAnalyzer:
    """Classify pytest failures and extract workspace-local traceback paths."""

    __test__ = False

    _RULES: dict[str, tuple[FailureCategory, str, str]] = {
        "ModuleNotFoundError": (
            "import",
            "A required Python module could not be found.",
            "Check dependency declarations, installation and import paths.",
        ),
        "ImportError": (
            "import",
            "A module or symbol could not be imported.",
            "Check module availability, exports and dependency compatibility.",
        ),
        "SyntaxError": (
            "syntax",
            "Python encountered invalid syntax.",
            "Inspect the reported source file and line for syntax errors.",
        ),
        "IndentationError": (
            "syntax",
            "Python encountered invalid indentation.",
            "Inspect indentation around the reported source location.",
        ),
        "TabError": (
            "syntax",
            "Inconsistent tabs and spaces were detected.",
            "Check indentation consistency in the affected file.",
        ),
        "TypeError": (
            "type",
            "An operation received an incompatible type or arguments.",
            "Inspect argument types, function signatures and conversions.",
        ),
        "AttributeError": (
            "attribute",
            "An object does not expose the requested attribute.",
            "Check the object's type, available attributes and initialization.",
        ),
        "NameError": (
            "name",
            "A referenced name is not defined.",
            "Check spelling, scope, imports and variable initialization.",
        ),
        "UnboundLocalError": (
            "name",
            "A local variable was accessed before assignment.",
            "Inspect variable assignment paths and local scope.",
        ),
        "AssertionError": (
            "assertion",
            "An assertion condition evaluated to false.",
            "Compare expected and actual values and inspect the test assumptions.",
        ),
        "ValueError": (
            "runtime",
            "An operation received a value it could not accept.",
            "Inspect input values and the validation or conversion logic.",
        ),
        "KeyError": (
            "runtime",
            "A requested dictionary key was not present.",
            "Inspect dictionary contents and key assumptions.",
        ),
        "IndexError": (
            "runtime",
            "A sequence index was outside the available range.",
            "Check sequence length and index boundaries.",
        ),
        "ZeroDivisionError": (
            "runtime",
            "A division operation attempted to divide by zero.",
            "Check denominator values and zero-value handling.",
        ),
    }

    @staticmethod
    def _extract_source_paths(traceback: str | None) -> list[str]:
        """Return safe Python paths from the sandbox's fixed mount point.

        Test execution always mounts a sanitized workspace at ``/workspace``.
        Absolute host paths and paths outside that mount are deliberately
        ignored, so diagnostic output cannot cause arbitrary file reads.
        """

        if not traceback:
            return []

        paths: list[str] = []
        seen: set[str] = set()

        for match in _WORKSPACE_FRAME_PATTERN.finditer(traceback):
            raw_path = match.group("path")
            relative = raw_path.removeprefix("/workspace/")
            normalized = relative.replace("\\", "/")
            parsed = PurePosixPath(normalized)

            if (
                not normalized
                or parsed.is_absolute()
                or ".." in parsed.parts
                or ":" in normalized
                or not normalized.endswith(".py")
            ):
                continue

            candidate = parsed.as_posix()

            if candidate not in seen:
                seen.add(candidate)
                paths.append(candidate)

        return paths

    @staticmethod
    def _evidence(message: str, traceback: str | None) -> list[str]:
        """Collect concise evidence without exposing unlimited output."""

        evidence: list[str] = []

        if message:
            evidence.append(message[:1000])

        if traceback:
            lines = [
                line.strip()
                for line in traceback.splitlines()
                if line.strip()
            ]
            evidence.extend(lines[-8:])

        return list(dict.fromkeys(evidence))[:10]

    def _classify(
        self,
        exception_type: str | None,
        message: str,
    ) -> tuple[FailureCategory, str, str]:
        """Determine a failure category and investigation guidance."""

        if exception_type in self._RULES:
            category, cause, investigation = self._RULES[exception_type]
            return category, cause, investigation

        if exception_type and exception_type.endswith("Error"):
            return (
                "runtime",
                f"An exception of type {exception_type} occurred.",
                "Inspect the exception traceback and the operation that raised it.",
            )

        if message.lstrip().startswith("assert "):
            return (
                "assertion",
                "A test assertion evaluated to false.",
                "Compare the expected and actual values.",
            )

        return (
            "unknown",
            "The available diagnostics do not establish a specific root cause.",
            "Inspect the complete traceback and reproduce the failure.",
        )

    def analyze(self, result: ParsedTestResult) -> FailureAnalysis:
        """Analyze parsed pytest diagnostics without modifying source files."""

        if result.status == "unknown":
            return FailureAnalysis(
                status="incomplete",
                summary="Test diagnostics are incomplete or unrecognized.",
            )

        if result.status == "succeeded":
            return FailureAnalysis(
                status="no_failures",
                summary="No test failures were reported.",
            )

        findings: list[FailureFinding] = []

        for failure in result.failures:
            category, cause, investigation = self._classify(
                failure.exception_type,
                failure.message,
            )

            findings.append(
                FailureFinding(
                    category=category,
                    test_id=failure.node_id,
                    exception_type=failure.exception_type,
                    message=failure.message,
                    likely_cause=cause,
                    evidence=self._evidence(
                        failure.message,
                        failure.traceback,
                    ),
                    recommended_investigation=investigation,
                    source_paths=self._extract_source_paths(failure.traceback),
                )
            )

        for collection_error in result.collection_errors:
            findings.append(
                FailureFinding(
                    category="collection",
                    test_id=collection_error.split(":", 1)[0],
                    message=collection_error,
                    likely_cause=(
                        "Pytest could not collect or initialize a test module."
                    ),
                    evidence=[collection_error[:1000]],
                    recommended_investigation=(
                        "Inspect import errors, test module initialization "
                        "and pytest collection configuration."
                    ),
                )
            )

        if not findings and (result.failed or result.errors):
            findings.append(
                FailureFinding(
                    category="unknown",
                    test_id="unknown",
                    message=result.summary,
                    likely_cause=(
                        "The test run failed, but individual failure details "
                        "were not available."
                    ),
                    evidence=[result.raw_output[-2000:]]
                    if result.raw_output
                    else [],
                    recommended_investigation=(
                        "Inspect the complete execution output and traceback."
                    ),
                    source_paths=self._extract_source_paths(result.raw_output),
                )
            )

        if not findings:
            return FailureAnalysis(
                status="no_failures",
                summary="No individual failure diagnostics were available.",
            )

        categories = sorted({finding.category for finding in findings})

        return FailureAnalysis(
            status="analyzed",
            total_failures=len(findings),
            findings=findings,
            summary=(
                f"Identified {len(findings)} failure finding(s). "
                f"Categories: {', '.join(categories)}."
            ),
        )
