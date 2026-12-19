from typing import Annotated

from fastapi import APIRouter, Depends, Query

from forgecode.api.dependencies import get_settings
from forgecode.api.workspace_schemas import (
    WorkspaceEditApplyRequest,
    WorkspaceEditApplyResponse,
    WorkspaceEditPreviewRequest,
    WorkspaceEditPreviewResponse,
    WorkspaceEntry,
    WorkspaceFileResponse,
    WorkspaceTreeResponse,
)
from forgecode.core.config import Settings
from forgecode.tools.file_editor import FileEditor
from forgecode.tools.filesystem import FileSystemTools

router = APIRouter(prefix="/workspace", tags=["Workspace"])


@router.get(
    "/tree",
    response_model=WorkspaceTreeResponse,
)
def inspect_workspace(
    settings: Annotated[Settings, Depends(get_settings)],
    path: Annotated[str, Query(min_length=1, max_length=1024)] = ".",
    recursive: bool = False,
    max_entries: Annotated[int, Query(ge=1, le=500)] = 100,
) -> WorkspaceTreeResponse:
    """Inspect files and directories within the configured workspace."""

    tools = FileSystemTools(settings.resolved_workspace_root)

    listing = tools.list_directory(
        path,
        recursive=recursive,
        max_entries=max_entries,
    )

    entries = [
        WorkspaceEntry(
            path=entry["path"],
            kind=entry["kind"],
            size_bytes=entry["size_bytes"],
        )
        for entry in listing["entries"]
    ]

    return WorkspaceTreeResponse(
        root=listing["root"],
        entries=entries,
        truncated=listing["truncated"],
    )


@router.get(
    "/file",
    response_model=WorkspaceFileResponse,
)
def read_workspace_file(
    path: Annotated[str, Query(min_length=1, max_length=1024)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> WorkspaceFileResponse:
    """Read a permitted UTF-8 text file from the workspace."""

    tools = FileSystemTools(settings.resolved_workspace_root)

    content = tools.read_file(path)

    return WorkspaceFileResponse(
        path=path,
        content=content,
    )


@router.post(
    "/edit/preview",
    response_model=WorkspaceEditPreviewResponse,
)
def preview_workspace_edit(
    request: WorkspaceEditPreviewRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> WorkspaceEditPreviewResponse:
    """Preview a proposed file edit without changing the workspace."""

    editor = FileEditor(settings.resolved_workspace_root)

    preview = editor.preview(request.proposal)

    return WorkspaceEditPreviewResponse(
        path=preview["path"],
        current_sha256=preview["current_sha256"],
        diff=preview["diff"],
        has_changes=preview["has_changes"],
    )


@router.post(
    "/edit/apply",
    response_model=WorkspaceEditApplyResponse,
)
def apply_workspace_edit(
    request: WorkspaceEditApplyRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> WorkspaceEditApplyResponse:
    """Apply a file edit only after explicit user confirmation."""

    editor = FileEditor(settings.resolved_workspace_root)

    result = editor.apply(
        request.proposal,
        approved=request.confirmation == "APPLY",
    )

    return WorkspaceEditApplyResponse(
        path=result["path"],
        sha256=result["sha256"],
    )