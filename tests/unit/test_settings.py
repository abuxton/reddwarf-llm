"""Tests for settings loading, env overrides and host normalisation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from reddwarf.config.settings import load_settings, normalise_host

ENV_VARS = [
    "OLLAMA_HOST",
    "REDDWARF_CHAT_MODEL",
    "REDDWARF_EMBED_MODEL",
    "REDDWARF_TEMPERATURE",
    "REDDWARF_K",
    "REDDWARF_SUBS_DIR",
    "REDDWARF_DB_PATH",
    "REDDWARF_THINK",
    "REDDWARF_TIMEOUT",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def test_defaults_load() -> None:
    settings = load_settings()
    assert settings.ollama.chat_model == "qwen2.5:7b"
    assert settings.ollama.embed_model == "nomic-embed-text"
    assert settings.ollama.host == "http://localhost:11434"
    assert settings.retrieval.k == 6
    assert settings.ollama.temperature == 0.4
    assert settings.paths.subs_dir == "data/reddwarfsubs"
    assert settings.paths.db_path == "data/reddwarf.db"


def test_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDDWARF_CHAT_MODEL", "llama3.2:3b")
    monkeypatch.setenv("REDDWARF_K", "3")
    monkeypatch.setenv("REDDWARF_DB_PATH", "/tmp/x.db")
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:9999")
    settings = load_settings()
    assert settings.ollama.chat_model == "llama3.2:3b"
    assert settings.retrieval.k == 3
    assert settings.paths.db_path == "/tmp/x.db"
    assert settings.ollama.host == "http://127.0.0.1:9999"


def test_custom_config_merges(tmp_path: Path) -> None:
    cfg = tmp_path / "custom.yaml"
    cfg.write_text("ollama:\n  embed_model: mxbai-embed-large\n")
    settings = load_settings(str(cfg))
    assert settings.ollama.embed_model == "mxbai-embed-large"
    assert settings.ollama.chat_model == "qwen2.5:7b"


def test_missing_config_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_settings(str(tmp_path / "nope.yaml"))


def test_invalid_k_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDDWARF_K", "0")
    with pytest.raises(ValidationError):
        load_settings()


def test_ollama_host_normalised() -> None:
    assert normalise_host("127.0.0.1:11434") == "http://127.0.0.1:11434"
    assert normalise_host("0.0.0.0") == "http://localhost:11434"
    assert normalise_host("0.0.0.0:8080") == "http://localhost:8080"
    assert normalise_host("http://h:1/") == "http://h:1"
    assert normalise_host("https://ollama.local") == "https://ollama.local"
    assert normalise_host("myhost") == "http://myhost:11434"
    assert normalise_host("[::1]:11434") == "http://[::1]:11434"
    assert normalise_host("[::1]") == "http://[::1]:11434"
    assert normalise_host("http://[fe80::1]:8080/") == "http://[fe80::1]:8080"


def test_think_defaults_to_model_choice() -> None:
    assert load_settings().ollama.think is None


@pytest.mark.parametrize(("value", "expected"), [("false", False), ("0", False), ("true", True)])
def test_think_env_override(monkeypatch: pytest.MonkeyPatch, value: str, expected: bool) -> None:
    monkeypatch.setenv("REDDWARF_THINK", value)
    assert load_settings().ollama.think is expected


def test_bad_host_port_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLLAMA_HOST", "localhost:abc")
    with pytest.raises(ValidationError, match="host"):
        load_settings()


def test_timeout_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDDWARF_TIMEOUT", "300")
    assert load_settings().ollama.timeout_seconds == 300.0


def test_empty_section_in_custom_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "c.yaml"
    cfg.write_text("ollama:\nretrieval:\n")
    monkeypatch.setenv("REDDWARF_CHAT_MODEL", "x")
    settings = load_settings(str(cfg))
    assert settings.ollama.chat_model == "x"
    assert settings.retrieval.k == 6
