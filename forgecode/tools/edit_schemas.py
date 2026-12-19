from pydantic import BaseModel, ConfigDict, Field


class FileEditProposal(BaseModel):
    """A proposed replacement for a workspace file."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(
        min_length=1,
        max_length=1024,
        description="Workspace-relative path of the file to edit.",
    )

    expected_sha256: str = Field(
        pattern=r"^[a-fA-F0-9]{64}$",
        description="SHA-256 hash of the file before editing.",
    )

    new_content: str = Field(
        max_length=262_144,
        description="Complete proposed replacement content.",
    )

    reason: str = Field(
        min_length=1,
        max_length=500,
        description="Explanation of why this file needs to be changed.",
    )