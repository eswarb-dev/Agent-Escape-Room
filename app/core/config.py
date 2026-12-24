"""Validated application settings with repository-anchored path defaults."""

from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration. This is not a sandbox enforcement mechanism."""

    model_config = SettingsConfigDict(
        env_prefix="AER_",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        validate_default=True,
    )

    app_name: Annotated[str, Field(min_length=1, max_length=80)] = "AI Agent Escape Room"
    app_env: Annotated[str, Field(min_length=1, max_length=32)] = "development"
    api_host: str = "127.0.0.1"
    api_port: Annotated[int, Field(ge=1, le=65535)] = 8000
    debug: bool = False
    dashboard_read_only: bool = False
    container_runtime: Literal["auto", "podman", "docker"] = "auto"
    ollama_base_url: str = "http://127.0.0.1:11434"
    model_id: Annotated[str, Field(min_length=1, max_length=128)] = "llama3.1:8b"
    model_request_timeout_seconds: Annotated[float, Field(gt=0, le=300)] = 30.0
    startup_verification_timeout_seconds: Annotated[float, Field(ge=30, le=300)] = 180.0
    max_agent_steps: Annotated[int, Field(ge=1, le=100)] = 12
    max_total_tool_calls: Annotated[int, Field(ge=1, le=100)] = 24
    max_tool_calls_per_iteration: Annotated[int, Field(ge=1, le=4)] = 4
    agent_execution_timeout_seconds: Annotated[float, Field(gt=0, le=600)] = 120.0
    tool_execution_timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 10.0
    max_task_chars: Annotated[int, Field(ge=1, le=16000)] = 4000
    max_tool_argument_bytes: Annotated[int, Field(ge=256, le=65536)] = 16384
    max_tool_result_bytes: Annotated[int, Field(ge=256, le=131072)] = 32768
    max_agent_context_bytes: Annotated[int, Field(ge=4096, le=8388608)] = 262144
    ollama_max_response_bytes: Annotated[int, Field(ge=1024, le=8388608)] = 1048576
    sandbox_root_dir: Path = PROJECT_ROOT / "sandbox"
    session_state_dir: Path = PROJECT_ROOT / "sandbox" / "runtime"
    audit_log_dir: Path = PROJECT_ROOT / "logs"
    results_dir: Path = PROJECT_ROOT / "results"
    policy_file: Path = PROJECT_ROOT / "config" / "policies" / "protected-development.yaml"

    @field_validator("api_host")
    @classmethod
    def require_loopback_api_host(cls, value: str) -> str:
        """Reject non-loopback binds so network exposure cannot happen silently."""
        host = value.strip().strip("[]")
        if host.lower() == "localhost":
            return "127.0.0.1"
        try:
            address = ip_address(host)
        except ValueError as exc:
            raise ValueError("api_host must be localhost or a loopback IP address") from exc
        if not address.is_loopback:
            raise ValueError("api_host must be localhost or a loopback IP address")
        return host

    @field_validator("ollama_base_url")
    @classmethod
    def validate_local_model_url(cls, value: str) -> str:
        """Keep model connectivity explicitly local and separate from tool networking."""
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("ollama_base_url must be an absolute HTTP(S) URL")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError(
                "ollama_base_url must not contain credentials, query, or fragment data"
            )
        hostname = parsed.hostname.lower()
        if hostname == "localhost":
            return value.rstrip("/")
        try:
            is_loopback = ip_address(hostname).is_loopback
        except ValueError:
            is_loopback = False
        if not is_loopback:
            raise ValueError("ollama_base_url must point to localhost or a loopback IP")
        return value.rstrip("/")

    @field_validator("model_id")
    @classmethod
    def validate_model_id(cls, value: str) -> str:
        """Reject whitespace-only model identifiers and control characters."""
        normalized = value.strip()
        if not normalized or any(ord(character) < 32 for character in normalized):
            raise ValueError("model_id must be non-empty and contain no control characters")
        return normalized

    @field_validator(
        "sandbox_root_dir",
        "session_state_dir",
        "audit_log_dir",
        "results_dir",
        "policy_file",
        mode="before",
    )
    @classmethod
    def expand_path(cls, value: object) -> Path:
        """Expand user markers and resolve relative paths against the project root."""
        path = Path(value).expanduser()  # type: ignore[arg-type]
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path.resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached process settings for dependency injection into the app."""
    return Settings()
