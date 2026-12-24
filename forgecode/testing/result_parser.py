import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TestFailure(BaseModel):
    """Details of an individual failed test."""

    __test__ = False

    model_config = ConfigDict(extra="forbid")

    node_id: str
    message: str = ""
    exception_type: str | None = None
    traceback: str | None = None


class ParsedTestResult(BaseModel):
    """Structured diagnostics extracted from pytest output."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "succeeded",
        "failed",
        "collection_error",
        "unknown",
    ]

    total: int = Field(default=0, ge=0)
    passed: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)
    errors: int = Field(default=0, ge=0)
    skipped: int = Field(default=0, ge=0)
    duration_seconds: float = Field(default=0.0, ge=0)

    failures: list[TestFailure] = Field(default_factory=list)
    collection_errors: list[str] = Field(default_factory=list)
    summary: str = ""
    raw_output: str = ""


class TestResultParser:
    """Parse pytest terminal output into structured diagnostics."""

    __test__ = False

    SUMMARY_PATTERN = re.compile(
        r"(?P<counts>(?:\d+\s+"
        r"(?:passed|failed|error|errors|skipped|"
        r"xfailed|xpassed|deselected|warnings?)"
        r"(?:,\s*|\s+))*?)"
        r"(?:in\s+(?P<duration>\d+(?:\.\d+)?)s)",
        re.IGNORECASE,
    )

    COUNT_PATTERN = re.compile(
        r"(?P<count>\d+)\s+(?P<kind>"
        r"passed|failed|error|errors|skipped|"
        r"xfailed|xpassed|deselected"
        r")",
        re.IGNORECASE,
    )

    FAILURE_PATTERN = re.compile(
        r"^FAILED\s+(?P<node_id>\S+)"
        r"(?:\s+-\s+(?P<message>.*))?$",
        re.MULTILINE,
    )

    COLLECTION_PATTERN = re.compile(
        r"^ERROR\s+(?P<location>\S+)"
        r"(?:\s+-\s+(?P<message>.*))?$",
        re.MULTILINE,
    )

    EXCEPTION_PATTERN = re.compile(
        r"(?m)^(?P<exception>[A-Za-z_][\w.]*Error|"
        r"[A-Za-z_][\w.]*Exception):\s*(?P<message>.*)$"
    )

    @staticmethod
    def _extract_traceback(output: str, node_id: str) -> str | None:
        """Extract the traceback associated with a failed test."""

        escaped_node = re.escape(node_id)
        pattern = re.compile(
            rf"_{0,2}.*?{escaped_node}.*?"
            rf"(?=\n_{3,}|\nFAILED\s|\n=+\s*\d+ failed|\Z)",
            re.DOTALL,
        )

        match = pattern.search(output)

        if match:
            return match.group(0).strip()

        return None

    def parse(self, stdout: str, stderr: str = "") -> ParsedTestResult:
        """Parse pytest output without discarding the original diagnostics."""

        output = "\n".join(
            part for part in (stdout, stderr) if part
        )

        counts = {
            "passed": 0,
            "failed": 0,
            "errors": 0,
            "skipped": 0,
        }

        duration = 0.0

        summary_match = self.SUMMARY_PATTERN.search(output)

        if summary_match:
            duration = float(summary_match.group("duration"))

            for match in self.COUNT_PATTERN.finditer(
                summary_match.group("counts")
            ):
                kind = match.group("kind").casefold()
                count = int(match.group("count"))

                if kind in {"error", "errors"}:
                    counts["errors"] += count
                elif kind in counts:
                    counts[kind] += count

        failures: list[TestFailure] = []

        for match in self.FAILURE_PATTERN.finditer(output):
            node_id = match.group("node_id")
            message = (match.group("message") or "").strip()

            exception_match = self.EXCEPTION_PATTERN.search(message)

            failures.append(
                TestFailure(
                    node_id=node_id,
                    message=message,
                    exception_type=(
                        exception_match.group("exception")
                        if exception_match
                        else None
                    ),
                    traceback=self._extract_traceback(output, node_id),
                )
            )

        collection_errors = [
            match.group("location")
            + (
                ": " + match.group("message")
                if match.group("message")
                else ""
            )
            for match in self.COLLECTION_PATTERN.finditer(output)
        ]

        total = sum(counts.values())

        if collection_errors:
            status = "collection_error"
        elif counts["failed"] or counts["errors"]:
            status = "failed"
        elif summary_match and counts["passed"] + counts["skipped"] > 0:
            status = "succeeded"
        else:
            status = "unknown"

        summary = (
            f"{total} tests: "
            f"{counts['passed']} passed, "
            f"{counts['failed']} failed, "
            f"{counts['errors']} errors, "
            f"{counts['skipped']} skipped."
        )

        return ParsedTestResult(
            status=status,
            total=total,
            passed=counts["passed"],
            failed=counts["failed"],
            errors=counts["errors"],
            skipped=counts["skipped"],
            duration_seconds=duration,
            failures=failures,
            collection_errors=collection_errors,
            summary=summary,
            raw_output=output,
        )
