"""Configuration defaulting, validation, and environment override tests."""

import pytest
from app.core.config import PROJECT_ROOT, Settings
from pydantic import ValidationError


def test_configuration_defaults_are_local_and_repository_anchored() -> None:
    settings = Settings(_env_file=None)

    assert settings.api_host == "127.0.0.1"
    assert settings.api_port == 8000
    assert settings.startup_verification_timeout_seconds == 180.0
    assert settings.ollama_base_url == "http://127.0.0.1:11434"
    assert settings.sandbox_root_dir == PROJECT_ROOT / "sandbox"
    assert settings.audit_log_dir == PROJECT_ROOT / "logs"
    assert settings.results_dir == PROJECT_ROOT / "results"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("api_port", 0),
        ("api_port", 65536),
        ("api_host", "0.0.0.0"),
        ("api_host", "example.org"),
        ("ollama_base_url", "https://example.org/api"),
        ("ollama_base_url", "http://user:password@127.0.0.1:11434"),
        ("model_request_timeout_seconds", 0),
        ("startup_verification_timeout_seconds", 29),
        ("startup_verification_timeout_seconds", 301),
        ("max_agent_steps", 0),
        ("max_agent_steps", 101),
        ("model_id", "   "),
    ],
)
def test_invalid_configuration_is_rejected(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})


def test_environment_variables_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AER_APP_NAME", "Configured Escape Room")
    monkeypatch.setenv("AER_API_PORT", "8123")
    monkeypatch.setenv("AER_MODEL_ID", "custom-local-model")

    settings = Settings(_env_file=None)

    assert settings.app_name == "Configured Escape Room"
    assert settings.api_port == 8123
    assert settings.model_id == "custom-local-model"
