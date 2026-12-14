import pytest
from pydantic import ValidationError

from forgecode.core.config import Settings


def test_settings_load_default_values(tmp_path):

    settings = Settings(
        workspace_root=tmp_path,
    )

    assert settings.app_name == "ForgeCode AI"
    assert settings.environment == "development"
    assert settings.log_level == "INFO"

    assert settings.resolved_workspace_root == tmp_path.resolve()


def test_settings_reject_placeholder_secret_in_production(
    tmp_path,
):

    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            workspace_root=tmp_path,
        )


def test_settings_accepts_environment_variables(
    monkeypatch,
    tmp_path,
):

    monkeypatch.setenv(
        "FORGECODE_LOG_LEVEL",
        "DEBUG",
    )

    settings = Settings(
        workspace_root=tmp_path,
    )

    assert settings.log_level == "DEBUG"
