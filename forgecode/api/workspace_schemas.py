from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from forgecode.tools.edit_schemas import FileEditProposal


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


class WorkspaceEditPreviewRequest(BaseModel):
    """Request to preview a proposed workspace edit."""

    model_config = ConfigDict(extra="forbid")

    proposal: FileEditProposal


class WorkspaceEditPreviewResponse(BaseModel):
    """Preview of a proposed file modification."""

    path: str
    current_sha256: str
    diff: str
    has_changes: bool


class WorkspaceEditApplyRequest(BaseModel):
    """Request to apply a proposed edit after human confirmation."""

    model_config = ConfigDict(extra="forbid")

    proposal: FileEditProposal

    confirmation: Literal["APPLY"] = Field(
        description="Explicit confirmation to apply the proposed file edit.",
    )


class WorkspaceEditApplyResponse(BaseModel):
    """Result of an approved workspace file modification."""

    path: str
    sha256: str