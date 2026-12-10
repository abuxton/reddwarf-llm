"""Settings: Ollama models, retrieval tuning and local data paths.

Priority (highest first): environment variables, custom YAML file, packaged defaults.yaml.
"""

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_OLLAMA_PORT = 11434


class OllamaSettings(BaseModel):
    """Where Ollama runs and which models it serves."""

    model_config = ConfigDict(validate_assignment=True)

    host: str = "http://localhost:11434"
    chat_model: str = "qwen2.5:7b"
    embed_model: str = "nomic-embed-text"
    temperature: float = Field(default=0.4, ge=0.0, le=2.0)
    timeout_seconds: float = Field(default=120.0, gt=0)
    # Thinking models (e.g. qwen3) reason before answering. None = the model's default;
    # False answers much faster. Leave None for models without a thinking mode.
    think: bool | None = None

    @field_validator("host")
    @classmethod
    def _normalise_host(cls, value: str) -> str:
        return normalise_host(value)


class RetrievalSettings(BaseModel):
    """How subtitles are chunked and how many excerpts are retrieved."""

    model_config = ConfigDict(validate_assignment=True)

    k: int = Field(default=6, ge=1, le=20)
    chunk_max_chars: int = Field(default=800, ge=100)
    chunk_overlap: int = Field(default=2, ge=0)
    scene_gap_ms: int = Field(default=8000, ge=0)


class PathSettings(BaseModel):
    """Local data locations (relative paths resolve from the working directory)."""

    model_config = ConfigDict(validate_assignment=True)

    subs_dir: str = "data/reddwarfsubs"
    db_path: str = "data/reddwarf.db"
    quotes_path: str | None = None  # None = the packaged quotes.json


class Settings(BaseModel):
    """Complete application settings."""

    model_config = ConfigDict(validate_assignment=True)

    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    paths: PathSettings = Field(default_factory=PathSettings)


# env var -> (section, field)
_ENV_OVERRIDES: dict[str, tuple[str, str]] = {
    "OLLAMA_HOST": ("ollama", "host"),
    "REDDWARF_CHAT_MODEL": ("ollama", "chat_model"),
    "REDDWARF_EMBED_MODEL": ("ollama", "embed_model"),
    "REDDWARF_TEMPERATURE": ("ollama", "temperature"),
    "REDDWARF_THINK": ("ollama", "think"),
    "REDDWARF_TIMEOUT": ("ollama", "timeout_seconds"),
    "REDDWARF_K": ("retrieval", "k"),
    "REDDWARF_SUBS_DIR": ("paths", "subs_dir"),
    "REDDWARF_DB_PATH": ("paths", "db_path"),
}


def normalise_host(host: str) -> str:
    """Turn an OLLAMA_HOST value (as Ollama itself accepts it) into a base URL.

    ``127.0.0.1:11434`` -> ``http://127.0.0.1:11434``; ``0.0.0.0`` (a bind address)
    -> ``http://localhost:11434``; trailing slashes are dropped. A host given without
    a scheme gets ``http://`` and, if it has no port, Ollama's default port. IPv6
    addresses keep their brackets.

    Raises:
        ValueError: if the port isn't a number.
    """
    raw = host.strip().rstrip("/")
    has_scheme = "://" in raw
    parts = urlsplit(raw if has_scheme else f"http://{raw}")
    hostname = parts.hostname or "localhost"
    if hostname == "0.0.0.0":
        hostname = "localhost"
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError(f"invalid port in Ollama host {host!r}") from exc
    if port is None and not has_scheme:
        port = DEFAULT_OLLAMA_PORT
    if ":" in hostname:  # IPv6 literal
        hostname = f"[{hostname}]"
    netloc = hostname if port is None else f"{hostname}:{port}"
    return urlunsplit((parts.scheme, netloc, parts.path.rstrip("/"), "", ""))


def load_settings(config_path: str | None = None) -> Settings:
    """Load settings from defaults.yaml, an optional custom YAML file and the environment.

    Raises:
        FileNotFoundError: if ``config_path`` does not exist.
        pydantic.ValidationError: if a value is out of range.
    """
    with open(Path(__file__).parent / "defaults.yaml") as f:
        data: dict[str, Any] = yaml.safe_load(f) or {}

    if config_path:
        config_file = Path(config_path)
        if not config_file.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")
        with open(config_file) as f:
            _deep_merge(data, yaml.safe_load(f) or {})

    for var, (section, field) in _ENV_OVERRIDES.items():
        value = os.getenv(var)
        if value:
            if not isinstance(data.get(section), dict):
                data[section] = {}
            data[section][field] = value

    return Settings(**data)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> None:
    """Deep-merge ``override`` into ``base`` in place."""
    for key, value in override.items():
        if value is None:  # an empty YAML section (`ollama:`) changes nothing
            continue
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
