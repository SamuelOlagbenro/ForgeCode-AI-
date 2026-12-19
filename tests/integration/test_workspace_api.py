from fastapi.testclient import TestClient

from forgecode.api.main import create_app
from forgecode.core.config import Settings


def create_workspace_client(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    settings = Settings(
        environment="testing",
        workspace_root=workspace,
    )

    app = create_app(settings)

    return TestClient(app), workspace


def test_workspace_tree_lists_project_files(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    (workspace / "src").mkdir()
    (workspace / "src" / "main.py").write_text(
        "print('ForgeCode')",
        encoding="utf-8",
    )

    with client:
        response = client.get(
            "/api/v1/workspace/tree",
            params={"recursive": True},
        )

    assert response.status_code == 200

    paths = [
        entry["path"]
        for entry in response.json()["entries"]
    ]

    assert "src" in paths
    assert "src/main.py" in paths


def test_workspace_file_returns_source_code(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    (workspace / "main.py").write_text(
        "print('ForgeCode AI')",
        encoding="utf-8",
    )

    with client:
        response = client.get(
            "/api/v1/workspace/file",
            params={"path": "main.py"},
        )

    assert response.status_code == 200
    assert response.json()["content"] == "print('ForgeCode AI')"


def test_workspace_api_blocks_path_traversal(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    outside_file = tmp_path / "private.txt"
    outside_file.write_text("private", encoding="utf-8")

    with client:
        response = client.get(
            "/api/v1/workspace/file",
            params={"path": "../private.txt"},
        )

    assert response.status_code == 403


def test_workspace_api_blocks_env_files(tmp_path):
    client, workspace = create_workspace_client(tmp_path)

    (workspace / ".env").write_text(
        "SECRET=value",
        encoding="utf-8",
    )

    with client:
        response = client.get(
            "/api/v1/workspace/file",
            params={"path": ".env"},
        )

    assert response.status_code == 403