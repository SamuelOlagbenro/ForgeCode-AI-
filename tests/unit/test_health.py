from forgecode.core.health import is_workspace_writable


def test_existing_workspace_is_writable(tmp_path):

    workspace = tmp_path / "workspace"

    workspace.mkdir()

    assert is_workspace_writable(workspace)


def test_missing_workspace_is_not_ready(tmp_path):

    workspace = tmp_path / "missing"

    assert not is_workspace_writable(workspace)
