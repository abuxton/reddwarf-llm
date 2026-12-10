"""Tests for the reddwarf command line."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from reddwarf.cli import main
from reddwarf.config.settings import Settings
from reddwarf.ollama import OllamaError
from tests.fakes import FakeChat, FakeEmbedder

FIXTURE_SUBS = str(Path(__file__).parent.parent / "fixtures" / "subs")


class FakeOllama(FakeEmbedder, FakeChat):
    def __init__(self, reply: str = "Holly here [1].") -> None:
        FakeEmbedder.__init__(self)
        FakeChat.__init__(self, reply)
        self.pulled: list[str] = []

    def ping(self) -> bool:
        return True

    def pull(self, model: str) -> None:
        self.pulled.append(model)


class BrokenOllama(FakeOllama):
    def ping(self) -> bool:
        return False

    def embed(self, model: str, texts: Sequence[str]) -> list[list[float]]:
        raise OllamaError("Can't reach Ollama at http://x. Start it with `ollama serve`.")

    def chat(self, model: str, messages: Sequence[Mapping[str, str]], *, temperature: float) -> str:
        raise OllamaError("unreachable")


@pytest.fixture(autouse=True)
def tmp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db = tmp_path / "rd.db"
    monkeypatch.setenv("REDDWARF_DB_PATH", str(db))
    monkeypatch.setenv("REDDWARF_SUBS_DIR", FIXTURE_SUBS)
    return db


def _factory(client: Any) -> Any:
    def make(settings: Settings) -> Any:
        return client

    return make


def test_cli_ingest_and_stats(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["ingest"]) == 0
    assert "1 episode" in capsys.readouterr().out
    assert main(["stats"]) == 0
    out = capsys.readouterr().out
    assert "Episodes: 1" in out
    assert "Indexed for nomic-embed-text: 0" in out


def test_cli_ingest_missing_dir(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert main(["ingest", "--subs-dir", str(tmp_path / "nope")]) == 1
    assert "make data" in capsys.readouterr().err


def test_cli_index_then_ask(capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeOllama("Rimmer and the soup, a sorry tale [1].")
    assert main(["ingest"]) == 0
    assert main(["index"], client_factory=_factory(fake)) == 0
    assert main(["ask", "What about the gazpacho soup?"], client_factory=_factory(fake)) == 0
    out = capsys.readouterr().out
    assert "Rimmer and the soup, a sorry tale [1]." in out
    assert "Sources:" in out
    assert "The End (01-01)" in out


def test_cli_ask_with_bookends(capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeOllama()
    main(["ingest"])
    main(["index"], client_factory=_factory(fake))
    capsys.readouterr()
    assert main(["ask", "--bookends", "curry?"], client_factory=_factory(fake)) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].startswith("“") and lines[-1].startswith("“")


def test_cli_ask_before_ingest(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["ask", "anything"], client_factory=_factory(FakeOllama())) == 1
    assert "make ingest" in capsys.readouterr().err


def test_cli_ask_before_index(capsys: pytest.CaptureFixture[str]) -> None:
    main(["ingest"])
    assert main(["ask", "anything"], client_factory=_factory(FakeOllama())) == 1
    assert "make index" in capsys.readouterr().err


def test_cli_reports_ollama_error(capsys: pytest.CaptureFixture[str]) -> None:
    main(["ingest"])
    assert main(["index"], client_factory=_factory(BrokenOllama())) == 1
    err = capsys.readouterr().err
    assert "ollama serve" in err
    assert "Traceback" not in err


def test_cli_chat_loop(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeOllama("Hello, Dave [1].")
    main(["ingest"])
    main(["index"], client_factory=_factory(fake))
    inputs = iter(["hi there", "", "and the curry?", "quit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    assert main(["chat"], client_factory=_factory(fake)) == 0
    assert capsys.readouterr().out.count("Hello, Dave [1].") == 2
    # Second question carries the first exchange as history.
    second_messages = fake.chat_calls[1][1]
    assert {"role": "assistant", "content": "Hello, Dave [1]."} in second_messages


def test_cli_chat_ends_on_eof(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeOllama()
    main(["ingest"])
    main(["index"], client_factory=_factory(fake))

    def eof(prompt: str = "") -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    assert main(["chat"], client_factory=_factory(fake)) == 0


def test_cli_reports_invalid_setting(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REDDWARF_K", "abc")
    assert main(["stats"]) == 1
    err = capsys.readouterr().err
    assert "retrieval.k" in err
    assert "Traceback" not in err


def test_cli_ask_passes_think_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeOllama()
    main(["ingest"])
    main(["index"], client_factory=_factory(fake))
    monkeypatch.setenv("REDDWARF_THINK", "false")
    assert main(["ask", "curry?"], client_factory=_factory(fake)) == 0
    assert fake.think_flags == [False]


class FlakyOllama(FakeOllama):
    """Fails the first chat request, then works."""

    def chat(self, model: str, messages: Sequence[Mapping[str, str]], **kwargs: Any) -> str:
        if not self.chat_calls:
            self.chat_calls.append((model, [], 0.0))
            raise OllamaError("Ollama didn't answer within 120 s.")
        return super().chat(model, messages, **kwargs)


def test_cli_chat_survives_failed_question(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FlakyOllama("Second time lucky [1].")
    main(["ingest"])
    main(["index"], client_factory=_factory(fake))
    inputs = iter(["first", "second", "quit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    assert main(["chat"], client_factory=_factory(fake)) == 0
    captured = capsys.readouterr()
    assert "didn't answer" in captured.err
    assert "Second time lucky [1]." in captured.out


def test_cli_check_ok(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check"], client_factory=_factory(FakeOllama())) == 0
    assert "Ollama is running" in capsys.readouterr().out


def test_cli_check_down(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check"], client_factory=_factory(BrokenOllama())) == 1
    assert "ollama serve" in capsys.readouterr().err


def test_cli_pull(capsys: pytest.CaptureFixture[str]) -> None:
    fake = FakeOllama()
    assert main(["pull", "nomic-embed-text", "qwen2.5:7b"], client_factory=_factory(fake)) == 0
    assert fake.pulled == ["nomic-embed-text", "qwen2.5:7b"]


def test_cli_bad_host_port(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OLLAMA_HOST", "localhost:abc")
    assert main(["stats"]) == 1
    err = capsys.readouterr().err
    assert "ollama.host" in err
    assert "Traceback" not in err
