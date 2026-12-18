import pytest
from pydantic import ValidationError

from forgecode.core.config import Settings


def test_settings_load_default_values(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    settings = Settings(workspace_root=tmp_path)

    assert settings.app_name == "ForgeCode AI"
    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.model_variant == "base"
    assert settings.active_model_name == "Qwen/Qwen2.5-Coder-3B-Instruct"
    assert settings.resolved_workspace_root == tmp_path.resolve()


def test_settings_selects_forgecode_v2_alias(tmp_path):
    settings = Settings(
        workspace_root=tmp_path,
        model_variant="forgecode_v2",
        model_v2_name="forgecode-v2",
    )

    assert settings.active_model_name == "forgecode-v2"


def test_settings_rejects_unknown_model_variant(tmp_path):
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {
                "workspace_root": tmp_path,
                "model_variant": "unknown",
            }
        )


def test_settings_rejects_duplicate_model_ids(tmp_path):
    with pytest.raises(ValidationError):
        Settings(
            workspace_root=tmp_path,
            model_name="same-model",
            model_v2_name="same-model",
        )


def test_settings_reject_placeholder_secret_in_production(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            workspace_root=tmp_path,
        )


def test_settings_accepts_environment_variables(monkeypatch, tmp_path):
    monkeypatch.setenv("FORGECODE_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("FORGECODE_MODEL_VARIANT", "forgecode_v2")
    monkeypatch.setenv("FORGECODE_MODEL_V2_NAME", "forgecode-v2-test")

    settings = Settings(workspace_root=tmp_path)

    assert settings.log_level == "DEBUG"
    assert settings.active_model_name == "forgecode-v2-test"
