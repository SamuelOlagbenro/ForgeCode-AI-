from typing import Literal

from pydantic import BaseModel


class WorkspaceEntry(BaseModel):
    """A file or directory discovered in the workspace."""

    path: str
    kind: Literal["file", "directory"]
    size_bytes: int | None = None


class WorkspaceTreeResponse(BaseModel):
    """Response containing a bounded workspace listing."""

    root: str
    entries: list[WorkspaceEntry]
    truncated: bool


class WorkspaceFileResponse(BaseModel):
    """Response containing the contents of a workspace file."""

    path: str
    content: str