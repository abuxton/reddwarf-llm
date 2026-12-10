"""Tests for the Ollama HTTP client, against a fake server on localhost."""

import json
import socket
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from reddwarf.ollama import OllamaClient, OllamaError


@dataclass
class FakeOllama:
    url: str
    requests: list[tuple[str, str, Any]] = field(default_factory=list)
    responses: dict[str, tuple[int, Any]] = field(default_factory=dict)


@pytest.fixture
def fake() -> Iterator[FakeOllama]:
    state = FakeOllama(url="")

    class Handler(BaseHTTPRequestHandler):
        def _reply(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length)) if length else None
            state.requests.append((self.command, self.path, body))
            status, payload = state.responses.get(self.path, (404, {"error": "not found"}))
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = _reply  # noqa: N815
        do_POST = _reply  # noqa: N815

        def log_message(self, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield state
    server.shutdown()
    server.server_close()


def _closed_port_url() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{s.getsockname()[1]}"


def test_embed_posts_and_parses(fake: FakeOllama) -> None:
    fake.responses["/api/embed"] = (200, {"embeddings": [[0.1, 0.2], [0.3, 0.4]]})
    vectors = OllamaClient(fake.url).embed("nomic-embed-text", ["a", "b"])
    assert vectors == [[0.1, 0.2], [0.3, 0.4]]
    assert fake.requests == [
        ("POST", "/api/embed", {"model": "nomic-embed-text", "input": ["a", "b"]})
    ]


def test_chat_posts_and_parses(fake: FakeOllama) -> None:
    fake.responses["/api/chat"] = (
        200,
        {"message": {"role": "assistant", "content": "Everybody's dead, Dave."}},
    )
    messages = [{"role": "user", "content": "Where is everybody?"}]
    reply = OllamaClient(fake.url).chat("llama3.2:3b", messages, temperature=0.3)
    assert reply == "Everybody's dead, Dave."
    method, path, body = fake.requests[0]
    assert (method, path) == ("POST", "/api/chat")
    assert body == {
        "model": "llama3.2:3b",
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.3},
    }


def test_ping_true_when_up(fake: FakeOllama) -> None:
    fake.responses["/api/version"] = (200, {"version": "0.40.20"})
    assert OllamaClient(fake.url).ping() is True


def test_ping_false_when_down() -> None:
    assert OllamaClient(_closed_port_url(), timeout=2).ping() is False


def test_connection_refused_message() -> None:
    url = _closed_port_url()
    with pytest.raises(OllamaError) as err:
        OllamaClient(url, timeout=2).embed("nomic-embed-text", ["x"])
    assert "ollama serve" in str(err.value)
    assert url in str(err.value)


def test_missing_model_message(fake: FakeOllama) -> None:
    fake.responses["/api/chat"] = (404, {"error": 'model "x" not found, try pulling it first'})
    with pytest.raises(OllamaError) as err:
        OllamaClient(fake.url).chat("x", [{"role": "user", "content": "hi"}], temperature=0.7)
    assert "ollama pull x" in str(err.value)


def test_other_http_error_includes_server_message(fake: FakeOllama) -> None:
    fake.responses["/api/embed"] = (500, {"error": "out of memory"})
    with pytest.raises(OllamaError, match="out of memory"):
        OllamaClient(fake.url).embed("m", ["x"])


def test_malformed_response(fake: FakeOllama) -> None:
    fake.responses["/api/embed"] = (200, {"unexpected": True})
    with pytest.raises(OllamaError, match="Unexpected response"):
        OllamaClient(fake.url).embed("m", ["x"])


def test_chat_sends_think_flag(fake: FakeOllama) -> None:
    fake.responses["/api/chat"] = (200, {"message": {"role": "assistant", "content": "ok"}})
    OllamaClient(fake.url).chat(
        "qwen3", [{"role": "user", "content": "hi"}], temperature=0.4, think=False
    )
    assert fake.requests[0][2]["think"] is False


def _silent_server() -> tuple[socket.socket, str]:
    """A server that accepts connections but never answers."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(5)
    return s, f"http://127.0.0.1:{s.getsockname()[1]}"


def test_timeout_message_is_not_ollama_down() -> None:
    server, url = _silent_server()
    try:
        with pytest.raises(OllamaError) as err:
            OllamaClient(url, timeout=0.3).chat(
                "m", [{"role": "user", "content": "hi"}], temperature=0.4
            )
    finally:
        server.close()
    message = str(err.value)
    assert "REDDWARF_TIMEOUT" in message
    assert "ollama serve" not in message


def test_pull_posts_model(fake: FakeOllama) -> None:
    fake.responses["/api/pull"] = (200, {"status": "success"})
    OllamaClient(fake.url).pull("nomic-embed-text")
    assert fake.requests == [("POST", "/api/pull", {"model": "nomic-embed-text", "stream": False})]


def test_pull_reports_failure(fake: FakeOllama) -> None:
    fake.responses["/api/pull"] = (500, {"error": "pull model manifest: file does not exist"})
    with pytest.raises(OllamaError, match="manifest"):
        OllamaClient(fake.url).pull("nope")
