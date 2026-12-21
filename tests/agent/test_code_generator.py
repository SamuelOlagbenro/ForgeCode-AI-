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
from forgecode.repository.context import RepositoryContextBuilder
from forgecode.repository.source_reader import RepositorySourceReader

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
                    "Modify the greeting function to return the requested text."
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

        gateway = FakeModelGateway(json.dumps(VALID_GENERATED_CODE))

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

        assert proposal.new_content == ("def greet():\n    return 'Hello ForgeCode'\n")

        assert proposal.reason == ("Updated the greeting function.")

        # Generation must not modify the original file.
        assert "Hello'" in source.read_text(encoding="utf-8")

    asyncio.run(run_test())


def test_generates_correct_sha256_hash(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        original_content = "print('Original')\n"

        # Write exact bytes to avoid Windows newline conversion.
        source.write_bytes(original_content.encode("utf-8"))

        gateway = FakeModelGateway(json.dumps(VALID_GENERATED_CODE))

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
        )

        proposal = await generator.generate_proposal(
            task="Update the greeting function.",
            plan=create_plan(),
            target_path="main.py",
        )

        expected_hash = hashlib.sha256(source.read_bytes()).hexdigest()

        assert proposal.expected_sha256 == expected_hash

    asyncio.run(run_test())


def test_rejects_invalid_json_response(tmp_path):
    async def run_test():
        source = tmp_path / "main.py"

        source.write_text(
            "print('Hello')\n",
            encoding="utf-8",
        )

        gateway = FakeModelGateway("This is not valid JSON.")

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

        gateway = FakeModelGateway(json.dumps(invalid_response))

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

        gateway = FakeModelGateway(json.dumps(VALID_GENERATED_CODE))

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

        gateway = FakeModelGateway(json.dumps(VALID_GENERATED_CODE))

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

        gateway = FakeModelGateway(json.dumps(VALID_GENERATED_CODE))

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
        gateway = FakeModelGateway(json.dumps(VALID_GENERATED_CODE))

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


class RecordingSequenceGateway(ModelGateway):
    """Record requests and return predefined model responses."""

    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.requests: list[CompletionRequest] = []

    async def complete(
        self,
        request: CompletionRequest,
    ) -> ModelResponse:
        self.requests.append(request)

        if not self.responses:
            raise RuntimeError("No mock model responses remain.")

        return ModelResponse(
            content=self.responses.pop(0),
            model="forgecode-test",
        )

    async def close(self) -> None:
        pass


def test_codegen_uses_related_repository_source(tmp_path):
    async def run_test():
        target = tmp_path / "main.py"
        helper = tmp_path / "helpers.py"

        target.write_text(
            "def greet(name):\n    return name\n",
            encoding="utf-8",
        )

        helper_content = (
            "def format_name(name: str) -> str:\n    return name.strip().title()\n"
        )

        helper.write_bytes(helper_content.encode("utf-8"))

        gateway = RecordingSequenceGateway(
            responses=[
                json.dumps({"paths": ["helpers.py"]}),
                json.dumps(VALID_GENERATED_CODE),
            ]
        )

        generator = CodeEditGenerator(
            gateway,
            tmp_path,
            repository_context_builder=RepositoryContextBuilder(tmp_path),
            source_reader=RepositorySourceReader(tmp_path),
        )

        proposal = await generator.generate_proposal(
            task="Update the greeting function to use the existing name formatter.",
            plan=create_plan(),
            target_path="main.py",
        )

        assert proposal.path == "main.py"
        assert len(gateway.requests) == 2

        selection_payload = json.loads(gateway.requests[0].messages[1].content)

        assert "helpers.py" in selection_payload["candidate_paths"]
        assert "main.py" not in selection_payload["candidate_paths"]

        generation_message = gateway.requests[1].messages[1].content

        generation_payload = json.loads(generation_message.rsplit("\n\n", 1)[1])

        related_files = generation_payload["related_source_files"]["files"]

        assert "helpers.py" in related_files
        assert related_files["helpers.py"] == helper_content
        assert generation_payload["target_path"] == "main.py"

    asyncio.run(run_test())
