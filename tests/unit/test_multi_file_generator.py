import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from forgecode.agent.code_generator import CodeGenerationError
from forgecode.agent.multi_file_generator import MultiFileCodeGenerator
from forgecode.agent.schemas import PlanStep, TaskPlan
from forgecode.tools.multi_file_schemas import MultiFileEditProposal


def create_plan():
    return TaskPlan(
        objective="Implement coordinated authentication changes.",
        steps=[
            PlanStep(
                title="Update authentication",
                description="Implement the authentication module.",
            )
        ],
    )


def create_generator(tmp_path: Path, gateway):
    main_file = tmp_path / "main.py"
    auth_file = tmp_path / "auth.py"

    main_file.write_text("def main():\n    return True\n", encoding="utf-8")
    auth_file.write_text("def authenticate():\n    return False\n", encoding="utf-8")

    context_builder = MagicMock()
    context_builder.build.return_value = {
        "file_paths": ["main.py", "auth.py"],
        "summary": "A small Python application.",
    }

    return MultiFileCodeGenerator(
        gateway,
        tmp_path,
        repository_context_builder=context_builder,
    )


def test_generate_proposal_accepts_valid_multi_file_response(tmp_path):
    gateway = MagicMock()

    gateway.complete = AsyncMock(
        side_effect=[
            SimpleNamespace(
                content=json.dumps({"paths": ["main.py", "auth.py"]})
            ),
            SimpleNamespace(
                content=json.dumps(
                    {
                        "edits": [
                            {
                                "path": "main.py",
                                "new_content": "def main():\n    return 'updated'\n",
                                "reason": "Update application entry point.",
                            },
                            {
                                "path": "auth.py",
                                "new_content": "def authenticate():\n    return True\n",
                                "reason": "Implement authentication.",
                            },
                        ]
                    }
                )
            ),
        ]
    )

    generator = create_generator(tmp_path, gateway)

    proposal = asyncio.run(
        generator.generate_proposal(
            task="Implement authentication.",
            plan=create_plan(),
        )
    )

    assert isinstance(proposal, MultiFileEditProposal)
    assert len(proposal.edits) == 2
    assert {edit.path for edit in proposal.edits} == {
        "main.py",
        "auth.py",
    }

    assert (tmp_path / "main.py").read_text(encoding="utf-8") == (
        "def main():\n    return True\n"
    )


def test_generate_proposal_rejects_invalid_model_selection(tmp_path):
    gateway = MagicMock()

    gateway.complete = AsyncMock(
        return_value=SimpleNamespace(
            content='{"paths": ["../../outside.py"]}'
        )
    )

    generator = create_generator(tmp_path, gateway)

    with pytest.raises(
        CodeGenerationError,
        match="valid repository files",
    ):
        asyncio.run(
            generator.generate_proposal(
                task="Implement authentication.",
                plan=create_plan(),
            )
        )


def test_generate_proposal_rejects_malformed_generation_response(tmp_path):
    gateway = MagicMock()

    gateway.complete = AsyncMock(
        side_effect=[
            SimpleNamespace(
                content=json.dumps({"paths": ["main.py"]})
            ),
            SimpleNamespace(content="not valid JSON"),
        ]
    )

    generator = create_generator(tmp_path, gateway)

    with pytest.raises(
        CodeGenerationError,
        match="invalid multi-file proposal",
    ):
        asyncio.run(
            generator.generate_proposal(
                task="Update the application.",
                plan=create_plan(),
            )
        )


def test_generate_proposal_rejects_unselected_paths(tmp_path):
    gateway = MagicMock()

    gateway.complete = AsyncMock(
        side_effect=[
            SimpleNamespace(
                content=json.dumps({"paths": ["main.py"]})
            ),
            SimpleNamespace(
                content=json.dumps(
                    {
                        "edits": [
                            {
                                "path": "secret.py",
                                "new_content": "print('unauthorized')",
                                "reason": "Invalid path test.",
                            }
                        ]
                    }
                )
            ),
        ]
    )

    generator = create_generator(tmp_path, gateway)

    with pytest.raises(
        CodeGenerationError,
        match="was not supplied",
    ):
        asyncio.run(
            generator.generate_proposal(
                task="Update the application.",
                plan=create_plan(),
            )
        )


def test_generate_proposal_rejects_duplicate_paths(tmp_path):
    gateway = MagicMock()

    gateway.complete = AsyncMock(
        side_effect=[
            SimpleNamespace(
                content=json.dumps({"paths": ["main.py", "auth.py"]})
            ),
            SimpleNamespace(
                content=json.dumps(
                    {
                        "edits": [
                            {
                                "path": "main.py",
                                "new_content": "print('first')",
                                "reason": "First edit.",
                            },
                            {
                                "path": "main.py",
                                "new_content": "print('second')",
                                "reason": "Duplicate edit.",
                            },
                        ]
                    }
                )
            ),
        ]
    )

    generator = create_generator(tmp_path, gateway)

    with pytest.raises(
        CodeGenerationError,
        match="duplicate file paths",
    ):
        asyncio.run(
            generator.generate_proposal(
                task="Update the application.",
                plan=create_plan(),
            )
        )