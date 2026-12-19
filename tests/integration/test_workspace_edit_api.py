import hashlib
from typing import NotRequired, TypedDict

from fastapi.testclient import TestClient

from forgecode.api.main import create_app
from forgecode.core.config import Settings


class WorkspaceEditPayload(TypedDict):
    proposal: dict[str, str]
    confirmation: NotRequired[str]


def create_workspace_client(tmp_path):
    """Create a test client with an isolated workspace."""

    workspace = tmp_path / "workspace"
    workspace.mkdir()

    settings = Settings(
        environment="testing",
        workspace_root=workspace,
    )

    app = create_app(settings)

    return TestClient(app), workspace


def create_proposal_payload(source, new_content) -> WorkspaceEditPayload:
    """Build a file-edit proposal using the current file hash."""

    return {
        "proposal": {
            "path": "main.py",
            "expected_sha256": hashlib.sha256(
                source.read_bytes()
            ).hexdigest(),
            "new_content": new_content,
            "reason": "Update source code.",
        }
    }


def test_preview_endpoint_returns_diff_without_modifying_file(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    source = workspace / "main.py"
    source.write_bytes(b"print('Hello')\n")

    payload = create_proposal_payload(
        source,
        "print('ForgeCode')\n",
    )

    with client:
        response = client.post(
            "/api/v1/workspace/edit/preview",
            json=payload,
        )

    assert response.status_code == 200

    result = response.json()

    assert result["path"] == "main.py"
    assert result["has_changes"] is True
    assert "print('ForgeCode')" in result["diff"]

    # Preview must not modify the original file.
    assert source.read_bytes() == b"print('Hello')\n"


def test_apply_endpoint_rejects_missing_confirmation(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    source = workspace / "main.py"
    source.write_bytes(b"print('Hello')\n")

    payload = create_proposal_payload(
        source,
        "print('ForgeCode')\n",
    )

    with client:
        response = client.post(
            "/api/v1/workspace/edit/apply",
            json=payload,
        )

    assert response.status_code == 422

    # No modification should occur.
    assert source.read_bytes() == b"print('Hello')\n"


def test_apply_endpoint_rejects_invalid_confirmation(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    source = workspace / "main.py"
    source.write_bytes(b"print('Hello')\n")

    payload = create_proposal_payload(
        source,
        "print('ForgeCode')\n",
    )

    payload["confirmation"] = "REJECT"

    with client:
        response = client.post(
            "/api/v1/workspace/edit/apply",
            json=payload,
        )

    assert response.status_code == 422

    assert source.read_bytes() == b"print('Hello')\n"


def test_apply_endpoint_modifies_file_after_confirmation(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    source = workspace / "main.py"
    source.write_bytes(b"print('Hello')\n")

    payload = create_proposal_payload(
        source,
        "print('ForgeCode')\n",
    )

    payload["confirmation"] = "APPLY"

    with client:
        response = client.post(
            "/api/v1/workspace/edit/apply",
            json=payload,
        )

    assert response.status_code == 200

    result = response.json()

    assert result["path"] == "main.py"

    assert source.read_bytes() == b"print('ForgeCode')\n"


def test_apply_endpoint_rejects_stale_file_hash(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    source = workspace / "main.py"
    source.write_bytes(b"print('Hello')\n")

    payload = create_proposal_payload(
        source,
        "print('ForgeCode')\n",
    )

    payload["confirmation"] = "APPLY"

    # Simulate the file changing after the proposal was created.
    source.write_bytes(b"print('Changed externally')\n")

    with client:
        response = client.post(
            "/api/v1/workspace/edit/apply",
            json=payload,
        )

    assert response.status_code == 400

    assert source.read_bytes() == b"print('Changed externally')\n"