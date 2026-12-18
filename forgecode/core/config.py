from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal[
    "development",
    "testing",
    "staging",
    "production",
]

LogLevel = Literal[
    "DEBUG",
    "INFO",
    "WARNING",
    "ERROR",
    "CRITICAL",
]

ModelVariant = Literal["base", "forgecode_v2"]


class Settings(BaseSettings):
    """Centralised, validated application configuration."""

    model_config = SettingsConfigDict(
        env_prefix="FORGECODE_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=True,
    )

    app_name: str = "ForgeCode AI"
    environment: Environment = "development"
    log_level: LogLevel = "INFO"

    api_prefix: str = "/api/v1"
    request_id_header: str = "X-Request-ID"

    workspace_root: Path = Path("workspace")

    # The base model ID and the vLLM-registered LoRA alias are separate.
    # vLLM exposes the adapter as a model ID when --lora-modules is used.
    model_variant: ModelVariant = "base"
    model_name: str = Field(
        default="Qwen/Qwen2.5-Coder-3B-Instruct",
        min_length=1,
    )
    model_v2_name: str = Field(default="forgecode-v2", min_length=1)

    model_base_url: str = "http://127.0.0.1:8001/v1"
    model_api_key: SecretStr = SecretStr("local-development-key")

    model_timeout_seconds: float = Field(
        default=60.0,
        gt=0,
        le=600,
    )

    max_output_tokens: int = Field(
        default=2048,
        ge=1,
        le=32768,
    )

    model_max_retries: int = Field(
        default=2,
        ge=0,
        le=5,
    )

    model_retry_base_delay_seconds: float = Field(
        default=0.5,
        gt=0,
        le=10,
    )

    model_retry_max_delay_seconds: float = Field(
        default=4.0,
        gt=0,
        le=30,
    )

    @property
    def active_model_name(self) -> str:
        """Return the provider model ID selected for this deployment."""
        if self.model_variant == "forgecode_v2":
            return self.model_v2_name
        return self.model_name

    @property
    def resolved_workspace_root(self) -> Path:
        """Return an absolute workspace path."""
        return self.workspace_root.expanduser().resolve()

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if (
            self.environment == "production"
            and self.model_api_key.get_secret_value() == "local-development-key"
        ):
            raise ValueError("Production requires a configured model API key.")

        if self.model_name == self.model_v2_name:
            raise ValueError(
                "The base model ID and ForgeCode V2 adapter alias must differ."
            )

        return self
