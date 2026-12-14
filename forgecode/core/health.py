import os
from pathlib import Path


def is_workspace_writable(
    workspace_root: Path,
) -> bool:
    """Check whether the workspace exists and is writable."""

    return workspace_root.is_dir() and os.access(workspace_root, os.W_OK)
