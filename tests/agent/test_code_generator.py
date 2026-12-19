import asyncio
import hashlib
import json

import pytest

from forgecode.agent.code_generator import (
    CodeEditGenerator,
    CodeGenerationError,
)
from forgecode.agent.schemas import PlanStep, TaskPlan
from forgecode.core.exceptions import (
    WorkspaceAccessError,
    WorkspaceError,
)
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import (
    CompletionRequest,
    ModelResponse,
)

VALID_GENERATED_CODE = {
    "new_content": "def greet():\n    return 'Hello ForgeCode'\n",
    "reason": "Updated the greeting function.",
}


def create_plan() -> TaskPlan:
    """Create a valid implementation plan for testing."""

    return TaskPlan(
        objective="Update the application greeting function.",
        steps=[
            PlanStep(
                title="Update greeting function",
                description=(
                    "Modify the greeting function to return "
                    "the requested text."
                ),
            )
        ],
        assumptions=["The target Python file already exists."],
        risks=[],
    )


class FakeModelGateway(ModelGateway):
    """Mock model gateway for code generation tests."""

    def __init__(self, content: str) -> None:
        self.content = content

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        return ModelResponse(
            content=self.content,
            model="forgecode-test",
        )

    async def close(self) -> None:
        pass


def test_generates_valid_file_edit_proposal(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        source.write_text(
            "def greet():\n    return 'Hello'\n",
            encoding="utf-8",
        )

        gateway = FakeModelGateway(
            json.dumps(VALID_GENERATED_CODE)
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
        )

        proposal = await generator.generate_proposal(
            task="Update the greeting function.",
            plan=create_plan(),
            target_path="main.py",
        )

        assert proposal.path == "main.py"

        assert proposal.new_content == (
            "def greet():\n"
            "    return 'Hello ForgeCode'\n"
        )

        assert proposal.reason == (
            "Updated the greeting function."
        )

        # Generation must not modify the original file.
        assert "Hello'" in source.read_text(encoding="utf-8")

    asyncio.run(run_test())


def test_generates_correct_sha256_hash(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        original_content = "print('Original')\n"

        # Write exact bytes to avoid Windows newline conversion.
        source.write_bytes(original_content.encode("utf-8"))

        gateway = FakeModelGateway(
            json.dumps(VALID_GENERATED_CODE)
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
        )

        proposal = await generator.generate_proposal(
            task="Update the greeting function.",
            plan=create_plan(),
            target_path="main.py",
        )

        expected_hash = hashlib.sha256(
            source.read_bytes()
        ).hexdigest()

        assert proposal.expected_sha256 == expected_hash

    asyncio.run(run_test())


def test_rejects_invalid_json_response(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        source.write_text(
            "print('Hello')\n",
            encoding="utf-8",
        )

        gateway = FakeModelGateway(
            "This is not valid JSON."
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
        )

        with pytest.raises(CodeGenerationError):
            await generator.generate_proposal(
                task="Update the greeting function.",
                plan=create_plan(),
                target_path="main.py",
            )

    asyncio.run(run_test())


def test_rejects_invalid_generated_schema(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        source.write_text(
            "print('Hello')\n",
            encoding="utf-8",
        )

        invalid_response = {
            "new_content": "print('Updated')\n",
            "unexpected_field": "invalid",
        }

        gateway = FakeModelGateway(
            json.dumps(invalid_response)
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
        )

        with pytest.raises(CodeGenerationError):
            await generator.generate_proposal(
                task="Update the greeting function.",
                plan=create_plan(),
                target_path="main.py",
            )

    asyncio.run(run_test())


def test_rejects_empty_task(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        source.write_text(
            "print('Hello')\n",
            encoding="utf-8",
        )

        gateway = FakeModelGateway(
            json.dumps(VALID_GENERATED_CODE)
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
        )

        with pytest.raises(
            ValueError,
            match="Task description cannot be empty",
        ):
            await generator.generate_proposal(
                task=" ",
                plan=create_plan(),
                target_path="main.py",
            )

    asyncio.run(run_test())


def test_rejects_oversized_source_file(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        source.write_text(
            "A" * 100,
            encoding="utf-8",
        )

        gateway = FakeModelGateway(
            json.dumps(VALID_GENERATED_CODE)
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
            max_source_chars=50,
        )

        with pytest.raises(
            CodeGenerationError,
            match="exceeds",
        ):
            await generator.generate_proposal(
                task="Update the greeting function.",
                plan=create_plan(),
                target_path="main.py",
            )

    asyncio.run(run_test())


def test_rejects_sensitive_target_file(tmp_path):
    async def run_test():
        secret = tmp_path / ".env"

        secret.write_text(
            "SECRET=value",
            encoding="utf-8",
        )

        gateway = FakeModelGateway(
            json.dumps(VALID_GENERATED_CODE)
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
        )

        with pytest.raises(WorkspaceAccessError):
            await generator.generate_proposal(
                task="Modify the environment file.",
                plan=create_plan(),
                target_path=".env",
            )

    asyncio.run(run_test())


def test_rejects_missing_target_file(tmp_path):
    async def run_test():
        gateway = FakeModelGateway(
            json.dumps(VALID_GENERATED_CODE)
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
        )

        with pytest.raises(WorkspaceError):
            await generator.generate_proposal(
                task="Update the greeting function.",
                plan=create_plan(),
                target_path="missing.py",
            )

    asyncio.run(run_test())