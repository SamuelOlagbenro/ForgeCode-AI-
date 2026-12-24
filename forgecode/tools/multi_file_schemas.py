from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from forgecode.tools.edit_schemas import FileEditProposal

MAX_FILES_PER_TRANSACTION = 8


class MultiFileEditProposal(BaseModel):
    """A coordinated proposal to modify multiple workspace files."""

    model_config = ConfigDict(extra="forbid")

    edits: list[FileEditProposal] = Field(
        min_length=1,
        max_length=MAX_FILES_PER_TRANSACTION,
        description="File edits included in this transaction.",
    )

    @model_validator(mode="after")
    def validate_unique_paths(self) -> "MultiFileEditProposal":
        """Reject duplicate paths within a single transaction."""

        normalized_paths: set[str] = set()

        for edit in self.edits:
            normalized_path = edit.path.replace("\\", "/").casefold()

            if normalized_path in normalized_paths:
                raise ValueError(
                    f"Duplicate file path in transaction: {edit.path}"
                )

            normalized_paths.add(normalized_path)

        return self


class FileEditPreviewItem(BaseModel):
    """Preview information for one proposed file edit."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1024)
    current_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    diff: str
    has_changes: bool


class MultiFileEditPreview(BaseModel):
    """Complete preview of a multi-file editing transaction."""

    model_config = ConfigDict(extra="forbid")

    files: list[FileEditPreviewItem] = Field(
        min_length=1,
        max_length=MAX_FILES_PER_TRANSACTION,
    )

    total_files: int = Field(ge=1, le=MAX_FILES_PER_TRANSACTION)
    changed_files: int = Field(ge=0)
    unchanged_files: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_file_counts(self) -> "MultiFileEditPreview":
        """Ensure preview counts match the actual file previews."""

        if self.total_files != len(self.files):
            raise ValueError(
                "total_files must match the number of preview entries."
            )

        actual_changed = sum(
            1 for file in self.files if file.has_changes
        )

        if self.changed_files != actual_changed:
            raise ValueError(
                "changed_files does not match the preview entries."
            )

        if self.unchanged_files != self.total_files - actual_changed:
            raise ValueError(
                "unchanged_files does not match the preview entries."
            )

        return self


class FileEditResultItem(BaseModel):
    """Result information for one successfully updated file."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1024)
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


class MultiFileEditResult(BaseModel):
    """Outcome of an approved multi-file editing transaction."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["applied", "no_changes"]

    files: list[FileEditResultItem] = Field(
        max_length=MAX_FILES_PER_TRANSACTION,
    )

    total_files: int = Field(ge=1, le=MAX_FILES_PER_TRANSACTION)
    changed_files: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_result_counts(self) -> "MultiFileEditResult":
        """Ensure result metadata is internally consistent."""

        if self.total_files != len(self.files):
            raise ValueError(
                "total_files must match the number of result entries."
            )

        if self.changed_files > self.total_files:
            raise ValueError(
                "changed_files cannot exceed total_files."
            )

        if self.status == "no_changes" and self.changed_files != 0:
            raise ValueError(
                "A no_changes result cannot contain changed files."
            )

        if self.status == "applied" and self.changed_files == 0:
            raise ValueError(
                "An applied result must contain at least one changed file."
            )

        return self