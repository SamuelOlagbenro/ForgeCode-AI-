"""Unit tests for ForgeCode's autonomous correction generator."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from forgecode.agent.correction_generator import (
    CorrectionGenerationError,
    CorrectionGenerator,
)
from forgecode.agent.failure_context import FailureContext


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    """Create a temporary repository workspace."""

    source_dir = tmp_path / "src"
    source_dir.mkdir()

    (source_dir / "app.py").write_text(
        "def calculate():\n"
        "    return 1\n",
        encoding="utf-8",
    )

    (source_dir / "utils.py").write_text(
        "def helper():\n"
        "    return True\n",
        encoding="utf-8",
    )

    return tmp_path


@pytest.fixture
def failure_context(workspace: Path) -> FailureContext:
    """Create a failure context for generator tests."""

    source_content = (
        workspace / "src" / "app.py"
    ).read_bytes().decode("utf-8")

    failure_analysis = {
        "status": "analyzed",
        "summary": "A unit test failed.",
        "findings": [
            {
                "test_id": "tests/test_app.py::test_calculate",
                "category": "assertion_failure",
                "recommended_investigation": (
                    "Inspect the calculate function's return value."
                ),
            }
        ],
    }

    return FailureContext(
        summary="A unit test failed.",
        failure_analysis=failure_analysis,
        failed_test_ids=[
            "tests/test_app.py::test_calculate"
        ],
        failure_categories=["assertion_failure"],
        relevant_source_files={
            "src/app.py": source_content,
        },
        previous_attempts=[],
        recommended_investigations=[],
        omitted_paths=[],
        total_source_characters=len(source_content),
    )
@pytest.fixture
def gateway() -> MagicMock:
    """Create a mocked asynchronous model gateway."""

    mocked_gateway = MagicMock()

    mocked_gateway.complete = AsyncMock(
        return_value=SimpleNamespace(
            content=json.dumps(
                {
                    "diagnosis": "The function returns the wrong value.",
                    "confidence": 0.95,
                    "edits": [
                        {
                            "path": "src/app.py",
                            "new_content": (
                                "def calculate():\n"
                                "    return 2\n"
                            ),
                            "reason": "Correct the returned value.",
                        }
                    ],
                    "tests_to_run": [
                        "pytest tests/test_app.py",
                    ],
                }
            )
        )
    )

    return mocked_gateway


@pytest.fixture
def generator(
    gateway: MagicMock,
    workspace: Path,
) -> CorrectionGenerator:
    """Create a correction generator using the test workspace."""

    return CorrectionGenerator(
        gateway=gateway,
        workspace_root=workspace,
    )


@pytest.mark.asyncio
async def test_generates_valid_correction(
    generator: CorrectionGenerator,
    gateway: MagicMock,
    failure_context: FailureContext,
    workspace: Path,
) -> None:
    """A valid model response produces an approval-ready proposal."""

    result = await generator.generate(failure_context)

    assert result.diagnosis == "The function returns the wrong value."
    assert result.confidence == 0.95
    assert len(result.proposal.edits) == 1

    edit = result.proposal.edits[0]

    assert edit.path == "src/app.py"
    assert "return 2" in edit.new_content

    assert result.tests_to_run == [
        "pytest tests/test_app.py",
    ]

    gateway.complete.assert_awaited_once()

    # Generation must not modify the workspace.
    original_content = (workspace / "src" / "app.py").read_text(
        encoding="utf-8"
    )

    assert "return 1" in original_content


@pytest.mark.asyncio
async def test_rejects_invalid_json_response(
    generator: CorrectionGenerator,
    gateway: MagicMock,
    failure_context: FailureContext,
) -> None:
    """Invalid model JSON must produce a controlled error."""

    gateway.complete.return_value = SimpleNamespace(
        content="This is not valid JSON"
    )

    with pytest.raises(
        CorrectionGenerationError,
        match="invalid correction response",
    ):
        await generator.generate(failure_context)


@pytest.mark.asyncio
async def test_rejects_path_outside_source_bundle(
    generator: CorrectionGenerator,
    gateway: MagicMock,
    failure_context: FailureContext,
) -> None:
    """The model cannot introduce files outside the supplied source bundle."""

    gateway.complete.return_value = SimpleNamespace(
        content=json.dumps(
            {
                "diagnosis": "Attempted unauthorized file modification.",
                "confidence": 0.9,
                "edits": [
                    {
                        "path": "src/unauthorized.py",
                        "new_content": "print('modified')\n",
                        "reason": "Unauthorized modification.",
                    }
                ],
                "tests_to_run": [],
            }
        )
    )

    with pytest.raises(
        CorrectionGenerationError,
        match="not provided in the failure context",
    ):
        await generator.generate(failure_context)


@pytest.mark.asyncio
async def test_rejects_duplicate_paths(
    generator: CorrectionGenerator,
    gateway: MagicMock,
    failure_context: FailureContext,
) -> None:
    """Duplicate correction paths must be rejected."""

    gateway.complete.return_value = SimpleNamespace(
        content=json.dumps(
            {
                "diagnosis": "Duplicate file edits.",
                "confidence": 0.8,
                "edits": [
                    {
                        "path": "src/app.py",
                        "new_content": "def calculate():\n    return 2\n",
                        "reason": "First correction.",
                    },
                    {
                        "path": "src/app.py",
                        "new_content": "def calculate():\n    return 3\n",
                        "reason": "Second correction.",
                    },
                ],
                "tests_to_run": [],
            }
        )
    )

    with pytest.raises(
        CorrectionGenerationError,
        match="Duplicate correction path",
    ):
        await generator.generate(failure_context)


@pytest.mark.asyncio
async def test_rejects_empty_failure_context(
    generator: CorrectionGenerator,
) -> None:
    """Generation must stop when no source files are available."""

    empty_context = FailureContext.model_construct(
        summary="No source files available.",
        failure_analysis={
            "status": "unavailable",
            "summary": "Unable to inspect the failure.",
            "findings": [],
        },
        failed_test_ids=[],
        failure_categories=[],
        relevant_source_files={},
        previous_attempts=[],
        recommended_investigations=[],
        omitted_paths=[],
        total_source_characters=0,
    )

    with pytest.raises(
        CorrectionGenerationError,
        match="No source files are available",
    ):
        await generator.generate(empty_context)


@pytest.mark.asyncio
async def test_rejects_unchanged_file_content(
    generator: CorrectionGenerator,
    gateway: MagicMock,
    failure_context: FailureContext,
) -> None:
    """A correction must actually change the supplied file."""

    original_content = failure_context.relevant_source_files["src/app.py"]

    gateway.complete.return_value = SimpleNamespace(
        content=json.dumps(
            {
                "diagnosis": "No actual correction.",
                "confidence": 0.7,
                "edits": [
                    {
                        "path": "src/app.py",
                        "new_content": original_content,
                        "reason": "No change.",
                    }
                ],
                "tests_to_run": [],
            }
        )
    )

    with pytest.raises(
        CorrectionGenerationError,
        match="does not change",
    ):
        await generator.generate(failure_context)


@pytest.mark.asyncio
async def test_handles_gateway_failure(
    generator: CorrectionGenerator,
    gateway: MagicMock,
    failure_context: FailureContext,
) -> None:
    """Gateway failures must be converted into controlled errors."""

    gateway.complete.side_effect = RuntimeError(
        "Model provider unavailable."
    )

    with pytest.raises(
        CorrectionGenerationError,
        match="model request failed",
    ):
        await generator.generate(failure_context)


@pytest.mark.asyncio
async def test_enforces_maximum_file_limit(
    gateway: MagicMock,
    workspace: Path,
) -> None:
    """The generator must respect its configured file limit."""

    context = FailureContext.model_construct(
        summary="Multiple files need correction.",
        failure_analysis={
            "status": "analyzed",
            "summary": "Two files contain defects.",
            "findings": [],
        },
        failed_test_ids=[],
        failure_categories=["assertion_failure"],
        relevant_source_files={
            "src/app.py": "def calculate():\n    return 1\n",
            "src/utils.py": "def helper():\n    return True\n",
        },
        previous_attempts=[],
        recommended_investigations=[],
        omitted_paths=[],
        total_source_characters=60,
    )

    gateway.complete.return_value = SimpleNamespace(
        content=json.dumps(
            {
                "diagnosis": "Two files need correction.",
                "confidence": 0.9,
                "edits": [
                    {
                        "path": "src/app.py",
                        "new_content": "def calculate():\n    return 2\n",
                        "reason": "Fix calculation.",
                    },
                    {
                        "path": "src/utils.py",
                        "new_content": "def helper():\n    return False\n",
                        "reason": "Fix helper.",
                    },
                ],
                "tests_to_run": [],
            }
        )
    )

    limited_generator = CorrectionGenerator(
        gateway=gateway,
        workspace_root=workspace,
        max_files=1,
    )

    with pytest.raises(
        CorrectionGenerationError,
        match="maximum number of correction files",
    ):
        await limited_generator.generate(context)


@pytest.mark.asyncio
async def test_rejects_workspace_validation_failure(
    gateway: MagicMock,
    failure_context: FailureContext,
    tmp_path: Path,
) -> None:
    """A proposal must fail if its original file is missing."""

    empty_workspace = tmp_path / "empty"
    empty_workspace.mkdir()

    generator = CorrectionGenerator(
        gateway=gateway,
        workspace_root=empty_workspace,
    )

    with pytest.raises(
        CorrectionGenerationError,
        match="Could not read current workspace file",
    ):
        await generator.generate(failure_context)


@pytest.mark.asyncio
async def test_generation_does_not_apply_changes(
    generator: CorrectionGenerator,
    failure_context: FailureContext,
    workspace: Path,
) -> None:
    """Generating a proposal must never apply repository changes."""

    file_path = workspace / "src" / "app.py"

    original_content = file_path.read_text(
        encoding="utf-8"
    )

    result = await generator.generate(failure_context)

    assert result.proposal.edits

    current_content = file_path.read_text(
        encoding="utf-8"
    )

    assert current_content == original_content
    assert "return 1" in current_content
    assert "return 2" not in current_content